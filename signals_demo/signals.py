"""post_save signal receivers proving Django's default signal behavior."""

from contextvars import ContextVar
import threading
import time
from typing import Any

from django.db import DEFAULT_DB_ALIAS, connections
from django.db.models.signals import post_save
from django.dispatch import receiver
from django.utils import timezone

from .models import (
    MAX_SYNC_DELAY_MS,
    SyncSignalLog,
    SyncSignalRun,
    ThreadSignalLog,
    ThreadSignalRun,
    TransactionAuditLog,
    TransactionRecord,
)

# Optional per-execution collector used by run_transaction_proof() to observe
# in-transaction receiver execution even after a rollback removes DB rows.
transaction_proof_collector: ContextVar[dict[str, Any] | None] = ContextVar(
    "transaction_proof_collector",
    default=None,
)


@receiver(post_save, sender=SyncSignalRun, dispatch_uid="signals_demo.sync_proof")
def handle_sync_signal_run_created(
    sender, instance: SyncSignalRun, created: bool, using: str = DEFAULT_DB_ALIAS, **kwargs
) -> None:
    """Question 1: Sleeps inside post_save to prove the caller blocks until done."""
    if not created:
        return

    receiver_started_at = timezone.now()
    receiver_started_ns = time.monotonic_ns()

    bounded_delay_ms = max(0, min(int(instance.delay_ms), MAX_SYNC_DELAY_MS))
    time.sleep(bounded_delay_ms / 1000.0)

    receiver_finished_at = timezone.now()
    receiver_finished_ns = time.monotonic_ns()

    SyncSignalLog.objects.using(using).create(
        run=instance,
        receiver_started_at=receiver_started_at,
        receiver_started_ns=receiver_started_ns,
        receiver_finished_at=receiver_finished_at,
        receiver_finished_ns=receiver_finished_ns,
    )


@receiver(post_save, sender=ThreadSignalRun, dispatch_uid="signals_demo.thread_proof")
def handle_thread_signal_run_created(
    sender,
    instance: ThreadSignalRun,
    created: bool,
    using: str = DEFAULT_DB_ALIAS,
    **kwargs,
) -> None:
    """Question 2: Captures receiver thread identity to compare against the caller."""
    if not created:
        return

    current = threading.current_thread()
    ThreadSignalLog.objects.using(using).create(
        run=instance,
        receiver_thread_name=current.name,
        receiver_thread_id=threading.get_ident(),
        receiver_native_id=threading.get_native_id(),
    )


@receiver(
    post_save, sender=TransactionRecord, dispatch_uid="signals_demo.transaction_proof"
)
def handle_transaction_record_created(
    sender,
    instance: TransactionRecord,
    created: bool,
    using: str = DEFAULT_DB_ALIAS,
    **kwargs,
) -> None:
    """Question 3: Creates a related audit row in the caller's active transaction."""
    if not created:
        return

    db_connection = connections[using]
    log = TransactionAuditLog.objects.using(using).create(
        record=instance,
        message=f"Audit log created inside post_save for '{instance.label}'.",
        in_atomic_block=db_connection.in_atomic_block,
        db_alias=using,
    )

    collector = transaction_proof_collector.get()
    if collector is not None:
        collector["receiver_executed"] = True
        collector["record_id"] = instance.pk
        collector["audit_log_id"] = log.pk
        collector["in_atomic_block"] = db_connection.in_atomic_block
        collector["db_alias"] = using
        collector["audit_log_visible_in_receiver"] = (
            TransactionAuditLog.objects.using(using).filter(pk=log.pk).exists()
        )
