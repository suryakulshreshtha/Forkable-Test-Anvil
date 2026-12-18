"""Background worker: generates plans, runs tests and indexes documents.

python manage.py anvil_worker            # keep running (Ctrl+C to stop)
python manage.py anvil_worker --burst    # process what is queued, then exit
"""

from __future__ import annotations

import signal

from django.core.management.base import BaseCommand

from anvil.core import queue


class Command(BaseCommand):
    help = "Process background jobs (plan generation, test runs, document indexing)."

    def add_arguments(self, parser):
        parser.add_argument("--burst", action="store_true", help="exit when the queue is empty")
        parser.add_argument("--worker-id", default="", help="name shown in the dashboard")

    def handle(self, *args, **options):
        worker_id = options["worker_id"] or queue.default_worker_id()
        stopping = {"flag": False}

        def request_stop(signum, frame):
            if stopping["flag"]:
                raise KeyboardInterrupt
            stopping["flag"] = True
            self.stdout.write(self.style.WARNING("Stopping after the current job... (Ctrl+C again to force)"))

        try:
            signal.signal(signal.SIGINT, request_stop)
            signal.signal(signal.SIGTERM, request_stop)
        except ValueError:  # not in the main thread (e.g. tests)
            pass

        self.stdout.write(self.style.SUCCESS(f"Anvil worker {worker_id} started. Waiting for jobs..."))
        processed = queue.work(worker_id, burst=options["burst"], stop=lambda: stopping["flag"])
        self.stdout.write(f"Worker stopped after {processed} job(s).")
