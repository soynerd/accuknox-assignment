"""HTML view and CSRF-protected JSON API for the Rectangle custom class."""

import json

from django.http import HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import render
from django.views.decorators.http import require_http_methods, require_POST

from .forms import RectangleForm
from .rectangle import Rectangle


def _build_iteration_payload(rect: Rectangle) -> dict:
    first_pass = list(rect)
    second_pass = list(rect)
    return {
        "repr": repr(rect),
        "length": rect.length,
        "width": rect.width,
        "items": first_pass,
        "formatted_items": [str(item) for item in first_pass],
        "second_pass_items": second_pass,
        "reusable": first_pass == second_pass,
    }


@require_http_methods(["GET", "POST"])
def rectangle_view(request: HttpRequest) -> HttpResponse:
    result = None
    if request.method == "POST":
        form = RectangleForm(request.POST)
        if form.is_valid():
            rect = Rectangle(
                length=form.cleaned_data["length"],
                width=form.cleaned_data["width"],
            )
            result = _build_iteration_payload(rect)
    else:
        form = RectangleForm()
        # Show the default sample output immediately on first load for clarity.
        result = _build_iteration_payload(Rectangle(length=10, width=5))

    return render(
        request,
        "rectangle_demo/rectangle.html",
        {
            "active_nav": "rectangle",
            "form": form,
            "result": result,
        },
    )


@require_POST
def api_rectangle_iterate(request: HttpRequest) -> JsonResponse:
    if not request.body:
        return JsonResponse(
            {"errors": {"body": ["Request body must contain valid JSON."]}},
            status=400,
        )
    try:
        payload = json.loads(request.body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        return JsonResponse(
            {"errors": {"body": [f"Malformed JSON payload: {exc}"]}},
            status=400,
        )

    if not isinstance(payload, dict):
        return JsonResponse(
            {"errors": {"body": ["JSON payload must be an object."]}},
            status=400,
        )

    errors: dict[str, list[str]] = {}
    if "length" not in payload:
        errors["length"] = ["length is required."]
    if "width" not in payload:
        errors["width"] = ["width is required."]
    if errors:
        return JsonResponse({"errors": errors}, status=400)

    try:
        rect = Rectangle(length=payload["length"], width=payload["width"])
    except (TypeError, ValueError) as exc:
        return JsonResponse({"errors": {"__all__": [str(exc)]}}, status=400)

    return JsonResponse(_build_iteration_payload(rect), status=200)
