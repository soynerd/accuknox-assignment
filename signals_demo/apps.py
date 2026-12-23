from django.apps import AppConfig


class SignalsDemoConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "signals_demo"
    verbose_name = "Django Signals Demonstrations"

    def ready(self) -> None:
        # Import signal receivers once when the app registry is ready.
        from . import signals  # noqa: F401
