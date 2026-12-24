from django.urls import path

from . import views

app_name = "rectangle_api"

urlpatterns = [
    path("iterate/", views.api_rectangle_iterate, name="iterate"),
]
