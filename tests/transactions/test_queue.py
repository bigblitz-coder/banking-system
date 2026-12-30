from datetime import datetime, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest

from src.exceptions import TransactionError
from src.transactions import Transaction, TransactionPriority, TransactionStatus
from src.transactions.queue import TransactionQueue


def test_queue_respects_schedule_and_insertion_order(queue, sender, recipient) -> None:
    now = datetime.now()
    later = now + timedelta(hours=1)
    delayed = Transaction(
        sender,
        recipient,
        Decimal(1),
        scheduled_at=later,
        priority=TransactionPriority.HIGH,
    )
    first = Transaction(sender, recipient, Decimal(2), scheduled_at=now)
    second = Transaction(sender, recipient, Decimal(3), scheduled_at=now)
    for tx in (delayed, first, second):
        queue.add(tx)
    assert queue.next_ready(now) is first
    assert len(queue) == 3
    queue.cancel(first.transaction_id)
    assert queue.next_ready(now) is second
    queue.cancel(second.transaction_id)
    assert queue.next_ready(now) is None
    assert queue.next_ready(later) is delayed


def test_queue_selects_highest_ready_priority(queue, sender, recipient) -> None:
    low = Transaction(sender, recipient, Decimal(1), priority=TransactionPriority.LOW)
    high = Transaction(sender, recipient, Decimal(2), priority=TransactionPriority.HIGH)
    normal = Transaction(sender, recipient, Decimal(3))
    for tx in (low, high, normal):
        queue.add(tx)
    now = datetime.now()
    assert queue.next_ready(now) is high
    assert len(queue) == 3
    queue.cancel(high.transaction_id)
    assert queue.next_ready(now) is normal


def test_cancellation_and_duplicate_submission(
    queue, sender, recipient, processor
) -> None:
    tx = Transaction(sender, recipient, Decimal(10))
    queue.add(tx)
    assert tx.status is TransactionStatus.QUEUED
    with pytest.raises(TransactionError):
        queue.add(tx)
    with pytest.raises(TransactionError):
        TransactionQueue().add(tx)
    with pytest.raises(TransactionError):
        queue.cancel(uuid4())
    queue.cancel(tx.transaction_id)
    assert tx.status is TransactionStatus.CANCELLED
    assert tx.finished_at is not None
    assert tx.finished_at >= tx.created_at and tx.attempts == 0
    with pytest.raises(TransactionError):
        queue.add(tx)
    assert processor.process_ready(queue) == []
    assert (sender.balance, recipient.balance) == (Decimal(1000), Decimal(50))
