from django.urls import path

from . import views

app_name = "signals_demo"

urlpatterns = [
    path("sync/", views.sync_proof_view, name="sync_proof"),
    path("thread/", views.thread_proof_view, name="thread_proof"),
    path("transaction/", views.transaction_proof_view, name="transaction_proof"),
]
