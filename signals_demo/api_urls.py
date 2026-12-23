from django.urls import path

from . import views

app_name = "signals_api"

urlpatterns = [
    path("sync/", views.api_sync_signal, name="sync"),
    path("thread/", views.api_thread_signal, name="thread"),
    path("transaction/", views.api_transaction_signal, name="transaction"),
]
