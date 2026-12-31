import pytest
import sqlalchemy

import src.workers.delivery_tasks as tasks_module
from src.database.connection import Base, SessionLocal
from src.database.models import Notification, Recipient
from src.notifications.channels.base import DeliveryResult, NotificationChannel
from src.workers.delivery_tasks import deliver_notification


class FailingChannel(NotificationChannel):
    def send(self, message):
        raise RuntimeError("provider down")


class OkChannel(NotificationChannel):
    def send(self, message):
        return DeliveryResult(provider_message_id="test-msg-1")


@pytest.fixture()
def worker_db(tmp_path, monkeypatch):
    url = f"sqlite:///{tmp_path / 'worker.db'}"
    engine = sqlalchemy.create_engine(url, connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    monkeypatch.setattr(tasks_module, "SessionLocal", lambda: _session(engine))
    yield engine
    engine.dispose()


def _session(engine):
    from sqlalchemy.orm import sessionmaker

    maker = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    return maker()


def _seed(engine, with_email=True, channel="email"):
    from sqlalchemy.orm import sessionmaker

    maker = sessionmaker(bind=engine)
    with maker() as session:
        session.add(
            Recipient(
                recipient_id="merchant_001",
                entity_type="merchant",
                email="merchant@example.com" if with_email else None,
                phone="+15550001" if not with_email else None,
            )
        )
        session.add(
            Notification(
                notification_id="ntf_test_001",
                recipient_id="merchant_001",
                template_id="payment_received",
                client_id="payment_client",
                channel=channel,
                category="transactional",
                idempotency_key="payment_123_email",
                request_hash="hash",
                data={
                    "merchant_name": "Acme",
                    "amount": 500,
                    "currency": "INR",
                    "transaction_id": "payment_123",
                },
                status="QUEUED",
            )
        )
        session.commit()


def _status(engine):
    from sqlalchemy.orm import sessionmaker

    maker = sessionmaker(bind=engine)
    with maker() as session:
        return session.get(Notification, "ntf_test_001").status


def test_delivery_task_sends_and_marks_sent(worker_db, monkeypatch):
    _seed(worker_db)
    monkeypatch.setattr(tasks_module, "get_channel", lambda ch: OkChannel())

    result = deliver_notification.apply(args=["ntf_test_001", "email", "transactional"])

    assert result.get() == {
        "notification_id": "ntf_test_001",
        "provider_message_id": "test-msg-1",
    }
    assert _status(worker_db) == "SENT"


def test_delivery_task_marks_failed_on_permanent_error(worker_db, monkeypatch):
    _seed(worker_db, with_email=False)
    monkeypatch.setattr(tasks_module, "get_channel", lambda ch: OkChannel())

    # No email contact -> PermanentDeliveryError
    result = deliver_notification.apply(args=["ntf_test_001", "email", "transactional"])

    assert result.get() == {"notification_id": "ntf_test_001", "skipped": "permanent_error"}
    assert _status(worker_db) == "FAILED"


def test_delivery_task_retries_transient_failure_then_gives_up(worker_db, monkeypatch):
    _seed(worker_db)
    monkeypatch.setattr(tasks_module, "get_channel", lambda ch: FailingChannel())

    task = deliver_notification.apply(
        args=["ntf_test_001", "email", "transactional"],
        retry=True,
        retry_policy={"max_retries": 2},
    )

    with pytest.raises(RuntimeError, match="provider down"):
        task.get()
    # After exhausting retries the notification is dead-lettered
    assert _status(worker_db) == "DEAD_LETTERED"


def test_delivery_task_skips_stale_notification(worker_db, monkeypatch):
    _seed(worker_db)
    from sqlalchemy.orm import sessionmaker

    maker = sessionmaker(bind=worker_db)
    with maker() as session:
        session.get(Notification, "ntf_test_001").status = "SENT"
        session.commit()

    monkeypatch.setattr(tasks_module, "get_channel", lambda ch: OkChannel())

    result = deliver_notification.apply(args=["ntf_test_001", "email", "transactional"])

    assert result.get() == {"notification_id": "ntf_test_001", "skipped": "already_sent"}
    assert _status(worker_db) == "SENT"
