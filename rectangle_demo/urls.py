from django.urls import path

from . import views

app_name = "rectangle_demo"

urlpatterns = [
    path("", views.rectangle_view, name="index"),
]
