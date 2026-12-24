"""Comprehensive tests for Django Signals proofs (Q1, Q2, Q3), APIs, and security."""

from io import StringIO
import json
import os
import subprocess
import sys
import threading

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.db import IntegrityError, connections
from django.test import Client, TestCase, TransactionTestCase
from django.urls import reverse

from .models import (
    SyncSignalLog,
    SyncSignalRun,
    ThreadSignalLog,
    ThreadSignalRun,
    TransactionAuditLog,
    TransactionRecord,
)
from .services import run_sync_proof, run_thread_proof, run_transaction_proof
from .signals import transaction_proof_collector


class SyncSignalProofTests(TestCase):
    def test_sync_proof_blocks_caller_until_receiver_completes(self):
        result = run_sync_proof(name="Unit sync proof", delay_ms=100)

        self.assertTrue(result["is_proven"])
        self.assertTrue(result["ordering_valid"])
        self.assertTrue(result["elapsed_covers_delay"])
        self.assertEqual(result["verdict"], "SYNCHRONOUS")
        self.assertGreaterEqual(result["caller_duration_ms"], 95)
        self.assertGreaterEqual(result["receiver_duration_ms"], 95)
        self.assertEqual(
            [step["step"] for step in result["timeline"]],
            [
                "caller_before_save",
                "receiver_started",
                "receiver_finished",
                "caller_after_save",
            ],
        )

        run = SyncSignalRun.objects.select_related("signal_log").get(pk=result["id"])
        self.assertLessEqual(run.caller_started_ns, run.signal_log.receiver_started_ns)
        self.assertLess(
            run.signal_log.receiver_started_ns, run.signal_log.receiver_finished_ns
        )
        self.assertLessEqual(
            run.signal_log.receiver_finished_ns, run.caller_finished_ns
        )

    def test_direct_orm_create_and_update_does_not_retrigger_log(self):
        run = SyncSignalRun.objects.create(name="Direct ORM", delay_ms=60)
        self.assertTrue(run.is_proven)
        original_caller_end = run.caller_finished_ns
        original_log_id = run.signal_log.pk

        run.name = "Renamed run"
        run.save()
        run.refresh_from_db()

        self.assertEqual(SyncSignalLog.objects.count(), 1)
        self.assertEqual(run.signal_log.pk, original_log_id)
        self.assertEqual(run.caller_finished_ns, original_caller_end)

    def test_validation_and_db_constraint_reject_out_of_range_delay(self):
        with self.assertRaises(ValidationError):
            run_sync_proof(name="Too fast", delay_ms=10)
        with self.assertRaises(ValidationError):
            run_sync_proof(name="Too slow", delay_ms=5000)
        with self.assertRaises(ValidationError):
            run_sync_proof(name="   ", delay_ms=100)

        with self.assertRaises(IntegrityError):
            SyncSignalRun.objects.create(name="Constraint check", delay_ms=10)


class ThreadSignalProofTests(TestCase):
    def test_signal_runs_in_same_thread_as_caller(self):
        result = run_thread_proof(name="Main thread check")

        self.assertTrue(result["same_thread"])
        self.assertEqual(result["verdict"], "SAME THREAD")
        self.assertEqual(result["caller_thread_name"], result["receiver_thread_name"])
        self.assertEqual(result["caller_thread_id"], result["receiver_thread_id"])
        self.assertEqual(result["caller_native_id"], result["receiver_native_id"])

    def test_update_does_not_duplicate_thread_log(self):
        run = ThreadSignalRun.objects.create(name="Initial")
        run.name = "Updated"
        run.save()
        self.assertEqual(ThreadSignalLog.objects.count(), 1)


class ThreadWorkerSignalTests(TransactionTestCase):
    def test_signal_follows_custom_worker_thread(self):
        main_thread_id = threading.get_ident()
        captured: dict = {}
        errors: list[BaseException] = []

        def worker():
            try:
                captured["result"] = run_thread_proof(name="Worker thread check")
            except BaseException as exc:  # pragma: no cover - diagnostic capture
                errors.append(exc)
            finally:
                connections.close_all()

        t = threading.Thread(target=worker, name="TestSignalWorker")
        t.start()
        t.join(timeout=10)

        self.assertFalse(errors, f"Worker raised unexpectedly: {errors}")
        result = captured["result"]
        self.assertTrue(result["same_thread"])
        self.assertEqual(result["caller_thread_name"], "TestSignalWorker")
        self.assertEqual(result["receiver_thread_name"], "TestSignalWorker")
        self.assertNotEqual(result["caller_thread_id"], main_thread_id)
        self.assertEqual(result["caller_thread_id"], result["receiver_thread_id"])


class TransactionSignalProofTests(TransactionTestCase):
    def test_rollback_rolls_back_caller_and_signal_rows_together(self):
        result = run_transaction_proof(label="Rollback proof", simulate_error=True)

        self.assertTrue(result["is_proven"])
        self.assertEqual(result["verdict"], "SAME TRANSACTION (ROLLED BACK TOGETHER)")
        self.assertTrue(result["exception_raised"])
        self.assertTrue(result["receiver_executed"])
        self.assertTrue(result["in_atomic_block"])
        self.assertTrue(result["audit_log_visible_in_receiver"])
        self.assertIsNotNone(result["record_id"])
        self.assertIsNotNone(result["audit_log_id"])
        self.assertEqual(result["counts_before"]["transaction_record_count"], 0)
        self.assertEqual(result["counts_before"]["transaction_audit_log_count"], 0)
        self.assertEqual(result["counts_inside"]["transaction_record_count"], 1)
        self.assertEqual(result["counts_inside"]["transaction_audit_log_count"], 1)
        self.assertFalse(result["record_exists_after"])
        self.assertFalse(result["audit_log_exists_after"])
        self.assertEqual(TransactionRecord.objects.count(), 0)
        self.assertEqual(TransactionAuditLog.objects.count(), 0)
        self.assertIsNone(transaction_proof_collector.get())

    def test_commit_control_persists_caller_and_signal_rows(self):
        result = run_transaction_proof(label="Commit control", simulate_error=False)

        self.assertTrue(result["is_proven"])
        self.assertEqual(result["verdict"], "COMMIT CONTROL (BOTH PERSISTED)")
        self.assertFalse(result["exception_raised"])
        self.assertTrue(result["receiver_executed"])
        self.assertTrue(result["in_atomic_block"])
        self.assertTrue(result["record_exists_after"])
        self.assertTrue(result["audit_log_exists_after"])
        self.assertEqual(TransactionRecord.objects.count(), 1)
        self.assertEqual(TransactionAuditLog.objects.count(), 1)

    def test_autocommit_outside_atomic_block_works_without_collector(self):
        record = TransactionRecord.objects.create(label="Autocommit direct")
        self.assertEqual(TransactionAuditLog.objects.count(), 1)
        self.assertFalse(record.audit_log.in_atomic_block)

    def test_blank_label_raises_validation_error(self):
        with self.assertRaises(ValidationError):
            run_transaction_proof(label="   ", simulate_error=True)
        self.assertEqual(TransactionRecord.objects.count(), 0)
        self.assertEqual(TransactionAuditLog.objects.count(), 0)


class SignalsViewsAndApiTests(TestCase):
    def test_home_and_health_endpoints(self):
        response = self.client.get(reverse("home"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, reverse("signals_demo:sync_proof"))
        self.assertContains(response, reverse("signals_demo:thread_proof"))
        self.assertContains(response, reverse("signals_demo:transaction_proof"))
        self.assertContains(response, reverse("rectangle_demo:index"))

        health = self.client.get(reverse("api_health"))
        self.assertEqual(health.status_code, 200)
        self.assertEqual(health.json(), {"status": "ok"})

    def test_sync_html_prg_and_validation(self):
        url = reverse("signals_demo:sync_proof")
        self.assertEqual(self.client.get(url).status_code, 200)

        invalid = self.client.post(url, {"name": " ", "delay_ms": 10})
        self.assertEqual(invalid.status_code, 200)
        self.assertContains(invalid, "This field is required.")
        self.assertContains(invalid, "greater than or equal to 50")

        valid = self.client.post(
            url, {"name": "Browser sync check", "delay_ms": 80}, follow=True
        )
        self.assertEqual(valid.status_code, 200)
        self.assertContains(valid, "Proven: SYNCHRONOUS")
        self.assertContains(valid, "Browser sync check")

        # Refresh clears transient banner while keeping row in Recent Persisted Runs
        refreshed = self.client.get(url)
        self.assertContains(refreshed, "Awaiting run")
        self.assertContains(refreshed, "Browser sync check")

    def test_thread_html_prg_and_validation(self):
        url = reverse("signals_demo:thread_proof")
        self.assertEqual(self.client.get(url).status_code, 200)

        invalid = self.client.post(url, {"name": ""})
        self.assertEqual(invalid.status_code, 200)
        self.assertContains(invalid, "This field is required.")

        valid = self.client.post(url, {"name": "Browser thread check"}, follow=True)
        self.assertEqual(valid.status_code, 200)
        self.assertContains(valid, "Proven: SAME THREAD")
        self.assertContains(valid, "Browser thread check")

    def test_transaction_html_rollback_and_commit_control(self):
        url = reverse("signals_demo:transaction_proof")
        self.assertEqual(self.client.get(url).status_code, 200)

        rollback = self.client.post(
            url, {"label": "UI rollback", "simulate_error": "on"}, follow=True
        )
        self.assertEqual(rollback.status_code, 200)
        self.assertContains(rollback, "Proven: Rolled Back")
        self.assertEqual(TransactionRecord.objects.count(), 0)
        self.assertEqual(TransactionAuditLog.objects.count(), 0)

        commit = self.client.post(url, {"label": "UI commit"}, follow=True)
        self.assertEqual(commit.status_code, 200)
        self.assertContains(commit, "Control: Committed")
        self.assertEqual(TransactionRecord.objects.count(), 1)
        self.assertEqual(TransactionAuditLog.objects.count(), 1)

    def test_signals_json_apis_valid_and_invalid_inputs(self):
        sync_url = reverse("signals_api:sync")
        thread_url = reverse("signals_api:thread")
        tx_url = reverse("signals_api:transaction")

        # Sync API valid POST + GET
        res = self.client.post(
            sync_url,
            data=json.dumps({"name": "API Sync", "delay_ms": 60}),
            content_type="application/json",
        )
        self.assertEqual(res.status_code, 201)
        self.assertTrue(res.json()["is_proven"])
        self.assertEqual(self.client.get(sync_url).json()["count"], 1)

        # Sync API invalid payloads
        for body in [
            "",
            "{bad json",
            "[]",
            json.dumps({"name": " ", "delay_ms": 60}),
            json.dumps({"name": "Bool delay", "delay_ms": True}),
            json.dumps({"name": "Float delay", "delay_ms": 100.5}),
            json.dumps({"name": "Too low", "delay_ms": 10}),
            json.dumps({"name": "Too high", "delay_ms": 5000}),
        ]:
            bad = self.client.post(sync_url, data=body, content_type="application/json")
            self.assertEqual(bad.status_code, 400, msg=f"Expected 400 for body={body!r}")

        # Thread API valid POST + GET + invalid
        tres = self.client.post(
            thread_url,
            data=json.dumps({"name": "API Thread"}),
            content_type="application/json",
        )
        self.assertEqual(tres.status_code, 201)
        self.assertTrue(tres.json()["same_thread"])
        self.assertEqual(self.client.get(thread_url).json()["count"], 1)
        self.assertEqual(
            self.client.post(
                thread_url,
                data=json.dumps({"name": 123}),
                content_type="application/json",
            ).status_code,
            400,
        )

        # Transaction API valid POST + GET + invalid
        tx_res = self.client.post(
            tx_url,
            data=json.dumps({"label": "API Rollback", "simulate_error": True}),
            content_type="application/json",
        )
        self.assertEqual(tx_res.status_code, 200)
        self.assertTrue(tx_res.json()["is_proven"])
        self.assertEqual(
            self.client.get(tx_url).json(),
            {"transaction_record_count": 0, "transaction_audit_log_count": 0},
        )
        self.assertEqual(
            self.client.post(
                tx_url,
                data=json.dumps({"label": "Bad bool", "simulate_error": "yes"}),
                content_type="application/json",
            ).status_code,
            400,
        )

        # Wrong HTTP method returns 405
        self.assertEqual(self.client.delete(sync_url).status_code, 405)
        self.assertEqual(self.client.delete(thread_url).status_code, 405)
        self.assertEqual(self.client.delete(tx_url).status_code, 405)

    def test_csrf_protection_enforced_on_post_endpoints(self):
        csrf_client = Client(enforce_csrf_checks=True)
        self.assertEqual(
            csrf_client.post(
                reverse("signals_demo:sync_proof"), {"name": "No CSRF", "delay_ms": 60}
            ).status_code,
            403,
        )
        self.assertEqual(
            csrf_client.post(
                reverse("signals_api:thread"),
                data=json.dumps({"name": "No CSRF"}),
                content_type="application/json",
            ).status_code,
            403,
        )

    def test_admin_changelists_accessible_for_staff_only(self):
        # Anonymous users are redirected to admin login
        anon_res = self.client.get("/admin/signals_demo/syncsignalrun/")
        self.assertEqual(anon_res.status_code, 302)

        user_model = get_user_model()
        admin_user = user_model.objects.create_superuser(
            username="admin_tester",
            email="admin@example.com",
            password="StrongTestPassword!99",
        )
        self.client.force_login(admin_user)
        for model_slug in [
            "syncsignalrun",
            "syncsignallog",
            "threadsignalrun",
            "threadsignallog",
            "transactionrecord",
            "transactionauditlog",
        ]:
            res = self.client.get(f"/admin/signals_demo/{model_slug}/")
            self.assertEqual(res.status_code, 200, msg=f"Failed admin for {model_slug}")

    def test_management_command_runs_all_demos(self):
        stdout = StringIO()
        call_command(
            "run_assignment_demos",
            delay_ms=60,
            length=8,
            width=3,
            stdout=stdout,
        )
        output = stdout.getvalue()
        self.assertIn("Verdict: SYNCHRONOUS", output)
        self.assertIn("Verdict: SAME THREAD", output)
        self.assertIn("Verdict: SAME TRANSACTION (ROLLED BACK TOGETHER)", output)
        self.assertIn("{'length': 8}", output)
        self.assertIn("{'width': 3}", output)

    def test_production_mode_requires_secret_key(self):
        env = os.environ.copy()
        env["DJANGO_DEBUG"] = "False"
        env.pop("DJANGO_SECRET_KEY", None)
        proc = subprocess.run(
            [sys.executable, "manage.py", "check"],
            capture_output=True,
            text=True,
            env=env,
            check=False,
        )
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("DJANGO_SECRET_KEY", proc.stderr + proc.stdout)
