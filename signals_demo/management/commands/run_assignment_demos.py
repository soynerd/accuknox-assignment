"""Management command to run all four assignment proofs from the terminal."""

from django.core.management.base import BaseCommand

from rectangle_demo.rectangle import Rectangle
from signals_demo.services import (
    run_sync_proof,
    run_thread_proof,
    run_transaction_proof,
)


class Command(BaseCommand):
    help = "Run all AccuKnox Django assignment proofs (Signals Q1-Q3 and Rectangle)."

    def add_arguments(self, parser) -> None:
        parser.add_argument(
            "--delay-ms",
            type=int,
            default=300,
            help="Receiver sleep duration in milliseconds for Q1 (50-3000).",
        )
        parser.add_argument(
            "--length",
            type=int,
            default=10,
            help="Length integer passed to Rectangle (must be > 0).",
        )
        parser.add_argument(
            "--width",
            type=int,
            default=5,
            help="Width integer passed to Rectangle (must be > 0).",
        )

    def handle(self, *args, **options) -> None:
        delay_ms = options["delay_ms"]
        length = options["length"]
        width = options["width"]

        self.stdout.write("=== Topic 1, Question 1: Synchronous Execution ===")
        sync_result = run_sync_proof(name="CLI Sync Proof", delay_ms=delay_ms)
        self.stdout.write(f"Verdict: {sync_result['verdict']}")
        self.stdout.write(
            f"Caller duration: {sync_result['caller_duration_ms']} ms | "
            f"Receiver duration: {sync_result['receiver_duration_ms']} ms | "
            f"Configured delay: {sync_result['delay_ms']} ms"
        )
        for event in sync_result["timeline"]:
            self.stdout.write(
                f"  +{event['offset_ms']:>7.2f} ms  {event['step']} ({event['label']})"
            )

        self.stdout.write("\n=== Topic 1, Question 2: Same Thread ===")
        thread_result = run_thread_proof(name="CLI Thread Proof")
        self.stdout.write(f"Verdict: {thread_result['verdict']}")
        self.stdout.write(
            f"Caller:   name={thread_result['caller_thread_name']}, "
            f"id={thread_result['caller_thread_id']}, "
            f"native_id={thread_result['caller_native_id']}"
        )
        self.stdout.write(
            f"Receiver: name={thread_result['receiver_thread_name']}, "
            f"id={thread_result['receiver_thread_id']}, "
            f"native_id={thread_result['receiver_native_id']}"
        )

        self.stdout.write("\n=== Topic 1, Question 3: Same Database Transaction ===")
        tx_result = run_transaction_proof(
            label="CLI Atomic Rollback Proof", simulate_error=True
        )
        self.stdout.write(f"Verdict: {tx_result['verdict']}")
        self.stdout.write(
            f"Receiver executed: {tx_result['receiver_executed']} | "
            f"in_atomic_block: {tx_result['in_atomic_block']} | "
            f"visible inside tx: {tx_result['audit_log_visible_in_receiver']}"
        )
        self.stdout.write(
            f"Exists after rollback -> record: {tx_result['record_exists_after']}, "
            f"audit_log: {tx_result['audit_log_exists_after']}"
        )

        self.stdout.write("\n=== Topic 2: Rectangle Custom Class ===")
        rect = Rectangle(length=length, width=width)
        self.stdout.write(f"Instance: {rect!r}")
        for idx, item in enumerate(rect, start=1):
            self.stdout.write(f"  Iteration {idx}: {item}")
