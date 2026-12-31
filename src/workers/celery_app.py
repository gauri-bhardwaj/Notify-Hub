import os
from pathlib import Path

from celery import Celery

BROKER_URL = os.getenv("CELERY_BROKER_URL", "filesystem://")
BROKER_DIR = Path(os.getenv("CELERY_BROKER_DIR", "/tmp/celery-notifyhub"))
RESULT_BACKEND = os.getenv("CELERY_RESULT_BACKEND", "cache+memory://")

# The filesystem transport writes published messages to data_folder_out and
# reads consumed messages from data_folder_in. Publisher and worker share
# this config, so both point at one shared directory.
broker_dir = BROKER_DIR / "broker"
broker_dir.mkdir(parents=True, exist_ok=True)

celery_app = Celery(
    "notifyhub",
    broker=BROKER_URL,
    backend=RESULT_BACKEND,
    include=["src.workers.delivery_tasks"],
)
celery_app.conf.broker_transport_options = {
    "data_folder_in": str(broker_dir),
    "data_folder_out": str(broker_dir),
}

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_default_queue="default",
    # Acknowledge only after the task finishes; a worker crash mid-task
    # means the message is redelivered (at-least-once semantics).
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    # Route by category: transactional and promotional queues are isolated
    # so a marketing blast can never occupy workers that alerts depend on.
    task_routes={
        "tasks.deliver_notification": {
            "queue": "transactional",
        },
    },
)
