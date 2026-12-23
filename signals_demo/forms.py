from django import forms

from .models import (
    DEFAULT_SYNC_DELAY_MS,
    MAX_SYNC_DELAY_MS,
    MIN_SYNC_DELAY_MS,
)


class SyncSignalForm(forms.Form):
    name = forms.CharField(
        label="Run name",
        max_length=120,
        initial="Sync Signal Check",
        strip=True,
        widget=forms.TextInput(
            attrs={"placeholder": "e.g. Order saved check", "autocomplete": "off"}
        ),
    )
    delay_ms = forms.IntegerField(
        label="Receiver delay (ms)",
        initial=DEFAULT_SYNC_DELAY_MS,
        min_value=MIN_SYNC_DELAY_MS,
        max_value=MAX_SYNC_DELAY_MS,
        help_text=(
            f"Time the post_save receiver sleeps before returning "
            f"({MIN_SYNC_DELAY_MS}–{MAX_SYNC_DELAY_MS} ms)."
        ),
    )


class ThreadSignalForm(forms.Form):
    name = forms.CharField(
        label="Run name",
        max_length=120,
        initial="Thread Identity Check",
        strip=True,
        widget=forms.TextInput(
            attrs={"placeholder": "e.g. Request thread check", "autocomplete": "off"}
        ),
    )


class TransactionSignalForm(forms.Form):
    label = forms.CharField(
        label="Record label",
        max_length=120,
        initial="Atomic Rollback Check",
        strip=True,
        widget=forms.TextInput(
            attrs={"placeholder": "e.g. Payment ledger entry", "autocomplete": "off"}
        ),
    )
    simulate_error = forms.BooleanField(
        label="Raise simulated error after save() to trigger rollback",
        required=False,
        initial=True,
        help_text=(
            "Keep checked to prove both rows roll back together. "
            "Uncheck to run a commit control where both rows persist."
        ),
    )
