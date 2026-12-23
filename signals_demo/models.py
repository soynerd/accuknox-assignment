import threading
import time

from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import DEFAULT_DB_ALIAS, models
from django.utils import timezone

MIN_SYNC_DELAY_MS = 50
MAX_SYNC_DELAY_MS = 3000
DEFAULT_SYNC_DELAY_MS = 500


class SyncSignalRun(models.Model):
    """Stores caller-side timing for Question 1 (synchronous signal execution)."""

    name = models.CharField(max_length=120)
    delay_ms = models.PositiveIntegerField(
        default=DEFAULT_SYNC_DELAY_MS,
        validators=[
            MinValueValidator(MIN_SYNC_DELAY_MS),
            MaxValueValidator(MAX_SYNC_DELAY_MS),
        ],
        help_text=(
            f"Simulated work inside the post_save receiver "
            f"({MIN_SYNC_DELAY_MS}–{MAX_SYNC_DELAY_MS} ms)."
        ),
    )
    caller_started_at = models.DateTimeField(null=True, blank=True)
    caller_started_ns = models.BigIntegerField(null=True, blank=True)
    caller_finished_at = models.DateTimeField(null=True, blank=True)
    caller_finished_ns = models.BigIntegerField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(
                    delay_ms__gte=MIN_SYNC_DELAY_MS,
                    delay_ms__lte=MAX_SYNC_DELAY_MS,
                ),
                name="sync_signal_delay_ms_range",
            ),
        ]

    def __str__(self) -> str:
        return f"SyncSignalRun #{self.pk}: {self.name} ({self.delay_ms} ms)"

    def save(self, *args, **kwargs) -> None:
        is_create = self._state.adding
        db_alias = kwargs.get("using") or self._state.db or DEFAULT_DB_ALIAS

        if is_create:
            self.caller_started_at = timezone.now()
            self.caller_started_ns = time.monotonic_ns()

        super().save(*args, **kwargs)

        if is_create:
            finished_at = timezone.now()
            finished_ns = time.monotonic_ns()
            # Use QuerySet.update() so post_save is not triggered a second time.
            SyncSignalRun.objects.using(db_alias).filter(pk=self.pk).update(
                caller_finished_at=finished_at,
                caller_finished_ns=finished_ns,
            )
            self.caller_finished_at = finished_at
            self.caller_finished_ns = finished_ns

    @property
    def _log_or_none(self):
        return getattr(self, "signal_log", None)

    @property
    def caller_duration_ms(self) -> float | None:
        if self.caller_started_ns is None or self.caller_finished_ns is None:
            return None
        return round((self.caller_finished_ns - self.caller_started_ns) / 1_000_000, 2)

    @property
    def receiver_duration_ms(self) -> float | None:
        log = self._log_or_none
        if log is None:
            return None
        return log.receiver_duration_ms

    @property
    def ordering_valid(self) -> bool:
        log = self._log_or_none
        if (
            log is None
            or self.caller_started_ns is None
            or self.caller_finished_ns is None
        ):
            return False
        return (
            self.caller_started_ns
            <= log.receiver_started_ns
            < log.receiver_finished_ns
            <= self.caller_finished_ns
        )

    @property
    def elapsed_covers_delay(self) -> bool:
        duration = self.caller_duration_ms
        if duration is None:
            return False
        # Small 5 ms tolerance avoids flakiness from OS scheduler timer slack.
        return duration >= max(self.delay_ms - 5, 0)

    @property
    def is_proven(self) -> bool:
        return self.ordering_valid and self.elapsed_covers_delay


class SyncSignalLog(models.Model):
    """Stores receiver-side timing recorded by the post_save signal for Question 1."""

    run = models.OneToOneField(
        SyncSignalRun,
        on_delete=models.CASCADE,
        related_name="signal_log",
    )
    receiver_started_at = models.DateTimeField()
    receiver_started_ns = models.BigIntegerField()
    receiver_finished_at = models.DateTimeField()
    receiver_finished_ns = models.BigIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]

    def __str__(self) -> str:
        return f"SyncSignalLog for Run #{self.run_id} ({self.receiver_duration_ms} ms)"

    @property
    def receiver_duration_ms(self) -> float:
        return round(
            (self.receiver_finished_ns - self.receiver_started_ns) / 1_000_000, 2
        )


class ThreadSignalRun(models.Model):
    """Stores caller thread identity for Question 2 (same-thread signal execution)."""

    name = models.CharField(max_length=120)
    caller_thread_name = models.CharField(max_length=120, blank=True)
    caller_thread_id = models.BigIntegerField(null=True, blank=True)
    caller_native_id = models.BigIntegerField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]

    def __str__(self) -> str:
        return f"ThreadSignalRun #{self.pk}: {self.name} ({self.caller_thread_name})"

    def save(self, *args, **kwargs) -> None:
        if self._state.adding:
            current = threading.current_thread()
            self.caller_thread_name = current.name
            self.caller_thread_id = threading.get_ident()
            self.caller_native_id = threading.get_native_id()
        super().save(*args, **kwargs)

    @property
    def _log_or_none(self):
        return getattr(self, "signal_log", None)

    @property
    def same_thread(self) -> bool | None:
        log = self._log_or_none
        if log is None or self.caller_thread_id is None:
            return None
        return (
            self.caller_thread_id == log.receiver_thread_id
            and self.caller_thread_name == log.receiver_thread_name
            and self.caller_native_id == log.receiver_native_id
        )


class ThreadSignalLog(models.Model):
    """Stores receiver thread identity captured inside post_save for Question 2."""

    run = models.OneToOneField(
        ThreadSignalRun,
        on_delete=models.CASCADE,
        related_name="signal_log",
    )
    receiver_thread_name = models.CharField(max_length=120)
    receiver_thread_id = models.BigIntegerField()
    receiver_native_id = models.BigIntegerField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]

    def __str__(self) -> str:
        return (
            f"ThreadSignalLog for Run #{self.run_id} ({self.receiver_thread_name})"
        )


class TransactionRecord(models.Model):
    """Primary record created inside transaction.atomic() for Question 3."""

    label = models.CharField(max_length=120)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]

    def __str__(self) -> str:
        return f"TransactionRecord #{self.pk}: {self.label}"


class TransactionAuditLog(models.Model):
    """Audit row written by post_save inside the caller's DB transaction for Question 3."""

    record = models.OneToOneField(
        TransactionRecord,
        on_delete=models.CASCADE,
        related_name="audit_log",
    )
    message = models.CharField(max_length=255)
    in_atomic_block = models.BooleanField(default=False)
    db_alias = models.CharField(max_length=64, default=DEFAULT_DB_ALIAS)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]

    def __str__(self) -> str:
        return f"TransactionAuditLog for Record #{self.record_id}"
