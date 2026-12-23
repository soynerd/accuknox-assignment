"""Root URL configuration for the AccuKnox Django Trainee Assignment."""

from django.contrib import admin
from django.http import JsonResponse
from django.urls import include, path
from django.views.decorators.http import require_GET

from signals_demo.views import home_view


@require_GET
def health_check_view(_request):
    """Lightweight liveness endpoint."""
    return JsonResponse({"status": "ok"})


urlpatterns = [
    path("", home_view, name="home"),
    path("signals/", include("signals_demo.urls")),
    path("rectangle/", include("rectangle_demo.urls")),
    path("api/health/", health_check_view, name="api_health"),
    path("api/signals/", include("signals_demo.api_urls")),
    path("api/rectangle/", include("rectangle_demo.api_urls")),
    path("admin/", admin.site.urls),
]
