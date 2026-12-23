"""HTML views and CSRF-protected JSON API views for Django Signals proofs."""

import json
from typing import Any

from django.core.exceptions import ValidationError
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import redirect, render
from django.views.decorators.http import require_GET, require_http_methods

from .forms import SyncSignalForm, ThreadSignalForm, TransactionSignalForm
from .models import (
    DEFAULT_SYNC_DELAY_MS,
    MAX_SYNC_DELAY_MS,
    MIN_SYNC_DELAY_MS,
    SyncSignalRun,
    ThreadSignalRun,
)
from .services import (
    get_transaction_counts,
    run_sync_proof,
    run_thread_proof,
    run_transaction_proof,
    serialize_sync_run,
    serialize_thread_run,
    validate_non_empty_text,
)


def _parse_json_object(request: HttpRequest) -> dict[str, Any]:
    if not request.body:
        raise ValidationError({"body": "Request body must contain valid JSON."})
    try:
        payload = json.loads(request.body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValidationError({"body": f"Malformed JSON payload: {exc}"}) from exc
    if not isinstance(payload, dict):
        raise ValidationError({"body": "JSON payload must be an object."})
    return payload


def _validation_error_response(exc: ValidationError) -> JsonResponse:
    if hasattr(exc, "message_dict"):
        return JsonResponse({"errors": exc.message_dict}, status=400)
    return JsonResponse({"errors": {"__all__": exc.messages}}, status=400)


@require_GET
def home_view(request: HttpRequest) -> HttpResponse:
    context = {
        "active_nav": "home",
        "sync_count": SyncSignalRun.objects.count(),
        "thread_count": ThreadSignalRun.objects.count(),
        "transaction_counts": get_transaction_counts(),
    }
    return render(request, "home.html", context)


@require_http_methods(["GET", "POST"])
def sync_proof_view(request: HttpRequest) -> HttpResponse:
    if request.method == "POST":
        form = SyncSignalForm(request.POST)
        if form.is_valid():
            result = run_sync_proof(
                name=form.cleaned_data["name"],
                delay_ms=form.cleaned_data["delay_ms"],
            )
            request.session["last_sync_run_id"] = result["id"]
            return redirect("signals_demo:sync_proof")
    else:
        form = SyncSignalForm()

    latest_result = None
    last_id = request.session.pop("last_sync_run_id", None)
    if last_id is not None:
        run = (
            SyncSignalRun.objects.select_related("signal_log")
            .filter(pk=last_id)
            .first()
        )
        if run is not None:
            latest_result = serialize_sync_run(run)

    recent_runs = [
        serialize_sync_run(run)
        for run in SyncSignalRun.objects.select_related("signal_log")[:10]
    ]
    return render(
        request,
        "signals_demo/sync_proof.html",
        {
            "active_nav": "sync",
            "form": form,
            "latest_result": latest_result,
            "recent_runs": recent_runs,
        },
    )


@require_http_methods(["GET", "POST"])
def thread_proof_view(request: HttpRequest) -> HttpResponse:
    if request.method == "POST":
        form = ThreadSignalForm(request.POST)
        if form.is_valid():
            result = run_thread_proof(name=form.cleaned_data["name"])
            request.session["last_thread_run_id"] = result["id"]
            return redirect("signals_demo:thread_proof")
    else:
        form = ThreadSignalForm()

    latest_result = None
    last_id = request.session.pop("last_thread_run_id", None)
    if last_id is not None:
        run = (
            ThreadSignalRun.objects.select_related("signal_log")
            .filter(pk=last_id)
            .first()
        )
        if run is not None:
            latest_result = serialize_thread_run(run)

    recent_runs = [
        serialize_thread_run(run)
        for run in ThreadSignalRun.objects.select_related("signal_log")[:10]
    ]
    return render(
        request,
        "signals_demo/thread_proof.html",
        {
            "active_nav": "thread",
            "form": form,
            "latest_result": latest_result,
            "recent_runs": recent_runs,
        },
    )


@require_http_methods(["GET", "POST"])
def transaction_proof_view(request: HttpRequest) -> HttpResponse:
    if request.method == "POST":
        form = TransactionSignalForm(request.POST)
        if form.is_valid():
            result = run_transaction_proof(
                label=form.cleaned_data["label"],
                simulate_error=bool(form.cleaned_data["simulate_error"]),
            )
            request.session["last_transaction_proof"] = result
            return redirect("signals_demo:transaction_proof")
    else:
        form = TransactionSignalForm()

    latest_result = request.session.pop("last_transaction_proof", None)
    return render(
        request,
        "signals_demo/transaction_proof.html",
        {
            "active_nav": "transaction",
            "form": form,
            "latest_result": latest_result,
            "live_counts": get_transaction_counts(),
        },
    )


@require_http_methods(["GET", "POST"])
def api_sync_signal(request: HttpRequest) -> JsonResponse:
    if request.method == "GET":
        runs = [
            serialize_sync_run(run)
            for run in SyncSignalRun.objects.select_related("signal_log")[:20]
        ]
        return JsonResponse({"results": runs, "count": len(runs)})

    try:
        payload = _parse_json_object(request)
        name = validate_non_empty_text(payload.get("name"), "name", max_length=120)

        raw_delay = payload.get("delay_ms", DEFAULT_SYNC_DELAY_MS)
        if isinstance(raw_delay, bool) or not isinstance(raw_delay, int):
            raise ValidationError(
                {"delay_ms": "delay_ms must be an integer between 50 and 3000."}
            )
        if not (MIN_SYNC_DELAY_MS <= raw_delay <= MAX_SYNC_DELAY_MS):
            raise ValidationError(
                {
                    "delay_ms": (
                        f"delay_ms must be between {MIN_SYNC_DELAY_MS} "
                        f"and {MAX_SYNC_DELAY_MS}."
                    )
                }
            )

        result = run_sync_proof(name=name, delay_ms=raw_delay)
        return JsonResponse(result, status=201)
    except ValidationError as exc:
        return _validation_error_response(exc)


@require_http_methods(["GET", "POST"])
def api_thread_signal(request: HttpRequest) -> JsonResponse:
    if request.method == "GET":
        runs = [
            serialize_thread_run(run)
            for run in ThreadSignalRun.objects.select_related("signal_log")[:20]
        ]
        return JsonResponse({"results": runs, "count": len(runs)})

    try:
        payload = _parse_json_object(request)
        name = validate_non_empty_text(payload.get("name"), "name", max_length=120)
        result = run_thread_proof(name=name)
        return JsonResponse(result, status=201)
    except ValidationError as exc:
        return _validation_error_response(exc)


@require_http_methods(["GET", "POST"])
def api_transaction_signal(request: HttpRequest) -> JsonResponse:
    if request.method == "GET":
        return JsonResponse(get_transaction_counts())

    try:
        payload = _parse_json_object(request)
        label = validate_non_empty_text(payload.get("label"), "label", max_length=120)

        simulate_error = payload.get("simulate_error", True)
        if not isinstance(simulate_error, bool):
            raise ValidationError(
                {"simulate_error": "simulate_error must be a boolean (true or false)."}
            )

        result = run_transaction_proof(label=label, simulate_error=simulate_error)
        return JsonResponse(result, status=200)
    except ValidationError as exc:
        return _validation_error_response(exc)
