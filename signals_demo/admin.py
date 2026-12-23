from django.contrib import admin

from .models import (
    SyncSignalLog,
    SyncSignalRun,
    ThreadSignalLog,
    ThreadSignalRun,
    TransactionAuditLog,
    TransactionRecord,
)


class SyncSignalLogInline(admin.StackedInline):
    model = SyncSignalLog
    extra = 0
    can_delete = False
    readonly_fields = (
        "receiver_started_at",
        "receiver_started_ns",
        "receiver_finished_at",
        "receiver_finished_ns",
        "receiver_duration_ms",
        "created_at",
    )


@admin.register(SyncSignalRun)
class SyncSignalRunAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "name",
        "delay_ms",
        "caller_duration_ms",
        "receiver_duration_ms",
        "is_proven",
        "created_at",
    )
    readonly_fields = (
        "caller_started_at",
        "caller_started_ns",
        "caller_finished_at",
        "caller_finished_ns",
        "caller_duration_ms",
        "receiver_duration_ms",
        "ordering_valid",
        "elapsed_covers_delay",
        "is_proven",
        "created_at",
    )
    inlines = [SyncSignalLogInline]


@admin.register(SyncSignalLog)
class SyncSignalLogAdmin(admin.ModelAdmin):
    list_display = ("id", "run", "receiver_duration_ms", "created_at")
    readonly_fields = (
        "run",
        "receiver_started_at",
        "receiver_started_ns",
        "receiver_finished_at",
        "receiver_finished_ns",
        "receiver_duration_ms",
        "created_at",
    )

    def has_add_permission(self, request):
        return False


class ThreadSignalLogInline(admin.StackedInline):
    model = ThreadSignalLog
    extra = 0
    can_delete = False
    readonly_fields = (
        "receiver_thread_name",
        "receiver_thread_id",
        "receiver_native_id",
        "created_at",
    )


@admin.register(ThreadSignalRun)
class ThreadSignalRunAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "name",
        "caller_thread_name",
        "caller_thread_id",
        "same_thread",
        "created_at",
    )
    readonly_fields = (
        "caller_thread_name",
        "caller_thread_id",
        "caller_native_id",
        "same_thread",
        "created_at",
    )
    inlines = [ThreadSignalLogInline]


@admin.register(ThreadSignalLog)
class ThreadSignalLogAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "run",
        "receiver_thread_name",
        "receiver_thread_id",
        "created_at",
    )
    readonly_fields = (
        "run",
        "receiver_thread_name",
        "receiver_thread_id",
        "receiver_native_id",
        "created_at",
    )

    def has_add_permission(self, request):
        return False


class TransactionAuditLogInline(admin.StackedInline):
    model = TransactionAuditLog
    extra = 0
    can_delete = False
    readonly_fields = ("message", "in_atomic_block", "db_alias", "created_at")


@admin.register(TransactionRecord)
class TransactionRecordAdmin(admin.ModelAdmin):
    list_display = ("id", "label", "created_at")
    readonly_fields = ("created_at",)
    inlines = [TransactionAuditLogInline]


@admin.register(TransactionAuditLog)
class TransactionAuditLogAdmin(admin.ModelAdmin):
    list_display = ("id", "record", "in_atomic_block", "db_alias", "created_at")
    readonly_fields = ("record", "message", "in_atomic_block", "db_alias", "created_at")

    def has_add_permission(self, request):
        return False
