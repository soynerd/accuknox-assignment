"""Service helpers executing each Django Signals proof and returning structured results."""

from typing import Any

from django.core.exceptions import ValidationError
from django.db import transaction

from .models import (
    DEFAULT_SYNC_DELAY_MS,
    SyncSignalRun,
    ThreadSignalRun,
    TransactionAuditLog,
    TransactionRecord,
)
from .signals import transaction_proof_collector


class _SimulatedRollbackError(RuntimeError):
    """Raised intentionally inside transaction.atomic() to trigger rollback."""


def serialize_sync_run(run: SyncSignalRun) -> dict[str, Any]:
    log = getattr(run, "signal_log", None)
    base_ns = run.caller_started_ns or 0

    timeline: list[dict[str, Any]] = []
    if run.caller_started_at is not None and run.caller_started_ns is not None:
        timeline.append(
            {
                "step": "caller_before_save",
                "label": "Caller enters save()",
                "timestamp": run.caller_started_at.isoformat(),
                "offset_ms": 0.0,
            }
        )
    if log is not None:
        timeline.append(
            {
                "step": "receiver_started",
                "label": "post_save receiver started",
                "timestamp": log.receiver_started_at.isoformat(),
                "offset_ms": round((log.receiver_started_ns - base_ns) / 1_000_000, 2),
            }
        )
        timeline.append(
            {
                "step": "receiver_finished",
                "label": "post_save receiver finished",
                "timestamp": log.receiver_finished_at.isoformat(),
                "offset_ms": round((log.receiver_finished_ns - base_ns) / 1_000_000, 2),
            }
        )
    if run.caller_finished_at is not None and run.caller_finished_ns is not None:
        timeline.append(
            {
                "step": "caller_after_save",
                "label": "Caller returns from save()",
                "timestamp": run.caller_finished_at.isoformat(),
                "offset_ms": round((run.caller_finished_ns - base_ns) / 1_000_000, 2),
            }
        )

    return {
        "id": run.pk,
        "name": run.name,
        "delay_ms": run.delay_ms,
        "caller_duration_ms": run.caller_duration_ms,
        "receiver_duration_ms": run.receiver_duration_ms,
        "ordering_valid": run.ordering_valid,
        "elapsed_covers_delay": run.elapsed_covers_delay,
        "is_proven": run.is_proven,
        "verdict": "SYNCHRONOUS" if run.is_proven else "INCONCLUSIVE",
        "timeline": timeline,
        "created_at": run.created_at.isoformat(),
    }


def serialize_thread_run(run: ThreadSignalRun) -> dict[str, Any]:
    log = getattr(run, "signal_log", None)
    same_thread = bool(run.same_thread)
    return {
        "id": run.pk,
        "name": run.name,
        "caller_thread_name": run.caller_thread_name,
        "caller_thread_id": run.caller_thread_id,
        "caller_native_id": run.caller_native_id,
        "receiver_thread_name": log.receiver_thread_name if log else None,
        "receiver_thread_id": log.receiver_thread_id if log else None,
        "receiver_native_id": log.receiver_native_id if log else None,
        "same_thread": same_thread,
        "verdict": "SAME THREAD" if same_thread else "DIFFERENT THREAD",
        "created_at": run.created_at.isoformat(),
    }


def get_transaction_counts() -> dict[str, int]:
    return {
        "transaction_record_count": TransactionRecord.objects.count(),
        "transaction_audit_log_count": TransactionAuditLog.objects.count(),
    }


def run_sync_proof(name: str, delay_ms: int = DEFAULT_SYNC_DELAY_MS) -> dict[str, Any]:
    """Run Question 1 proof: verify post_save blocks the caller until completion."""
    run = SyncSignalRun(name=name.strip(), delay_ms=delay_ms)
    run.full_clean()
    run.save()
    run = SyncSignalRun.objects.select_related("signal_log").get(pk=run.pk)
    return serialize_sync_run(run)


def run_thread_proof(name: str) -> dict[str, Any]:
    """Run Question 2 proof: verify post_save executes in the caller's thread."""
    run = ThreadSignalRun(name=name.strip())
    run.full_clean()
    run.save()
    run = ThreadSignalRun.objects.select_related("signal_log").get(pk=run.pk)
    return serialize_thread_run(run)


def run_transaction_proof(label: str, simulate_error: bool = True) -> dict[str, Any]:
    """Run Question 3 proof: verify post_save shares the caller's DB transaction."""
    cleaned_label = label.strip()
    candidate = TransactionRecord(label=cleaned_label)
    candidate.full_clean()

    counts_before = get_transaction_counts()
    collector: dict[str, Any] = {
        "receiver_executed": False,
        "record_id": None,
        "audit_log_id": None,
        "in_atomic_block": False,
        "db_alias": None,
        "audit_log_visible_in_receiver": False,
    }
    records_inside = counts_before["transaction_record_count"]
    logs_inside = counts_before["transaction_audit_log_count"]
    exception_raised = False
    exception_message = ""

    token = transaction_proof_collector.set(collector)
    try:
        try:
            with transaction.atomic():
                record = TransactionRecord.objects.create(label=cleaned_label)
                collector["record_id"] = record.pk
                records_inside = TransactionRecord.objects.count()
                logs_inside = TransactionAuditLog.objects.count()
                if simulate_error:
                    raise _SimulatedRollbackError(
                        "Simulated error after save() to trigger transaction rollback."
                    )
        except _SimulatedRollbackError as exc:
            exception_raised = True
            exception_message = str(exc)
    finally:
        transaction_proof_collector.reset(token)

    counts_after = get_transaction_counts()
    record_id = collector["record_id"]
    audit_log_id = collector["audit_log_id"]

    record_exists_after = (
        TransactionRecord.objects.filter(pk=record_id).exists()
        if record_id is not None
        else False
    )
    audit_log_exists_after = (
        TransactionAuditLog.objects.filter(pk=audit_log_id).exists()
        if audit_log_id is not None
        else False
    )

    if simulate_error:
        is_proven = (
            exception_raised
            and collector["receiver_executed"]
            and collector["in_atomic_block"]
            and collector["audit_log_visible_in_receiver"]
            and not record_exists_after
            and not audit_log_exists_after
            and counts_after == counts_before
        )
        verdict = (
            "SAME TRANSACTION (ROLLED BACK TOGETHER)" if is_proven else "INCONCLUSIVE"
        )
    else:
        is_proven = (
            not exception_raised
            and collector["receiver_executed"]
            and collector["in_atomic_block"]
            and collector["audit_log_visible_in_receiver"]
            and record_exists_after
            and audit_log_exists_after
            and counts_after["transaction_record_count"]
            == counts_before["transaction_record_count"] + 1
            and counts_after["transaction_audit_log_count"]
            == counts_before["transaction_audit_log_count"] + 1
        )
        verdict = (
            "COMMIT CONTROL (BOTH PERSISTED)" if is_proven else "INCONCLUSIVE"
        )

    return {
        "label": cleaned_label,
        "simulate_error": simulate_error,
        "exception_raised": exception_raised,
        "exception_message": exception_message,
        "receiver_executed": collector["receiver_executed"],
        "in_atomic_block": collector["in_atomic_block"],
        "db_alias": collector["db_alias"],
        "audit_log_visible_in_receiver": collector["audit_log_visible_in_receiver"],
        "record_id": record_id,
        "audit_log_id": audit_log_id,
        "record_exists_after": record_exists_after,
        "audit_log_exists_after": audit_log_exists_after,
        "counts_before": counts_before,
        "counts_inside": {
            "transaction_record_count": records_inside,
            "transaction_audit_log_count": logs_inside,
        },
        "counts_after": counts_after,
        "is_proven": is_proven,
        "verdict": verdict,
    }


def validate_non_empty_text(value: Any, field_name: str, max_length: int = 120) -> str:
    """Validate text fields consistently for JSON API endpoints."""
    if not isinstance(value, str):
        raise ValidationError({field_name: f"{field_name} must be a string."})
    stripped = value.strip()
    if not stripped:
        raise ValidationError({field_name: f"{field_name} cannot be blank."})
    if len(stripped) > max_length:
        raise ValidationError(
            {field_name: f"{field_name} must be at most {max_length} characters."}
        )
    return stripped
