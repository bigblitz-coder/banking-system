from datetime import UTC, datetime, timedelta
from decimal import Decimal
from unittest.mock import patch
from uuid import UUID, uuid4

import pytest

from src.accounts import BankAccount, Currency, PremiumAccount, SavingsAccount
from src.exceptions import InvalidOperationError, RateUnavailableError, TransactionError
from src.transaction_processor import TransactionProcessor
from src.transaction_queue import TransactionQueue
from src.transactions import (
    Transaction,
    TransactionPriority,
    TransactionStatus,
    TransactionType,
)


@pytest.fixture
def sender() -> BankAccount:
    return BankAccount("Иван", Currency.RUB, Decimal(1000))


@pytest.fixture
def recipient() -> BankAccount:
    return BankAccount("Анна", Currency.RUB, Decimal(50))


@pytest.fixture
def queue() -> TransactionQueue:
    return TransactionQueue()


@pytest.fixture
def processor():
    with patch("src.bank.datetime") as clock:
        clock.now.return_value = datetime(2026, 1, 1, 12)
        yield TransactionProcessor()


def test_new_transaction(sender, recipient) -> None:
    tx = Transaction(sender, recipient, Decimal(25))
    assert isinstance(tx.transaction_id, UUID)
    assert tx.transaction_type is TransactionType.INTERNAL
    assert tx.sender is sender and tx.recipient is recipient
    assert tx.currency is Currency.RUB and tx.amount == Decimal(25)
    assert tx.status is TransactionStatus.CREATED
    assert tx.priority is TransactionPriority.NORMAL
    assert tx.scheduled_at == tx.created_at
    assert tx.finished_at is None and tx.failure_reason is None
    assert tx.attempts == 0 and tx.fee == tx.credited_amount == 0


@pytest.mark.parametrize(
    ("field", "value", "error"),
    [
        ("sender", None, TransactionError),
        ("recipient", "Анна", TransactionError),
        ("amount", 10, InvalidOperationError),
        ("amount", Decimal(0), InvalidOperationError),
        ("amount", Decimal(-1), InvalidOperationError),
        ("amount", Decimal("NaN"), InvalidOperationError),
        ("amount", Decimal("Infinity"), InvalidOperationError),
        ("transaction_type", "external", TransactionError),
        ("priority", 1, TransactionError),
        ("scheduled_at", "12:00", TransactionError),
        ("scheduled_at", datetime(2026, 1, 1, tzinfo=UTC), TransactionError),
    ],
)
def test_invalid_transaction_creates_no_id_or_fields(
    sender, recipient, field, value, error
) -> None:
    data = {"sender": sender, "recipient": recipient, "amount": Decimal(10)}
    data[field] = value
    tx = Transaction.__new__(Transaction)
    with patch("src.transactions.uuid4") as generate_id:
        with pytest.raises(error):
            tx.__init__(**data)
        generate_id.assert_not_called()
    assert vars(tx) == {}


def test_reject_transfer_to_same_account(sender) -> None:
    with pytest.raises(TransactionError):
        Transaction(sender, sender, Decimal(1))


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
    assert tx.finished_at >= tx.created_at and tx.attempts == 0
    with pytest.raises(TransactionError):
        queue.add(tx)
    assert processor.process_ready(queue) == []
    assert (sender.balance, recipient.balance) == (Decimal(1000), Decimal(50))


def test_processor_leaves_future_transaction_queued(
    queue, sender, recipient, processor
) -> None:
    future = Transaction(
        sender, recipient, Decimal(5), scheduled_at=datetime.now() + timedelta(days=1)
    )
    ready = Transaction(sender, recipient, Decimal(50))
    queue.add(future)
    queue.add(ready)
    assert processor.process_ready(queue) == [ready]
    assert processor.process_ready(queue) == []
    assert future.status is TransactionStatus.QUEUED and future.attempts == 0
    assert ready.status is TransactionStatus.COMPLETED and ready.attempts == 1
    assert ready.finished_at >= ready.created_at
    assert ready.fee == 0 and ready.credited_amount == Decimal(50)
    assert (sender.balance, recipient.balance) == (Decimal(950), Decimal(100))
    with pytest.raises(TransactionError):
        queue.add(ready)


def test_external_fee_is_rounded_and_paid_by_sender(
    queue, sender, recipient, processor
) -> None:
    tx = Transaction(
        sender, recipient, Decimal("10.50"), transaction_type=TransactionType.EXTERNAL
    )
    queue.add(tx)
    processor.process_ready(queue)
    assert tx.fee == Decimal("0.11")
    assert sender.balance == Decimal("989.39")
    assert recipient.balance == Decimal("60.50")


def test_insufficient_funds_for_fee_does_not_move_money(
    queue, sender, recipient, processor
) -> None:
    tx = Transaction(
        sender, recipient, sender.balance, transaction_type=TransactionType.EXTERNAL
    )
    queue.add(tx)
    processor.process_ready(queue)
    assert tx.status is TransactionStatus.FAILED
    assert tx.fee == tx.credited_amount == 0
    assert (sender.balance, recipient.balance) == (Decimal(1000), Decimal(50))


@pytest.mark.parametrize("side", ["sender", "recipient"])
@pytest.mark.parametrize("action", ["freeze", "close"])
def test_status_is_checked_at_execution(queue, processor, side, action, caplog) -> None:
    sender = BankAccount("Иван", Currency.RUB)
    recipient = BankAccount("Анна", Currency.RUB)
    tx = Transaction(sender, recipient, Decimal(10))
    queue.add(tx)
    account = getattr(tx, side)
    if action == "freeze":
        account._freeze()
        reason = "Account is frozen"
    else:
        account._close()
        reason = "Account is closed"
    if side == "recipient":
        sender.deposit(Decimal(100))
    before = sender.balance, recipient.balance
    assert processor.process_ready(queue) == [tx]
    assert tx.status is TransactionStatus.FAILED and tx.attempts == 1
    assert tx.failure_reason == reason
    assert str(tx.transaction_id) in caplog.text and reason in caplog.text
    assert (sender.balance, recipient.balance) == before
    assert len(queue) == 0


def test_premium_can_use_remaining_overdraft(queue, processor, recipient) -> None:
    premium = PremiumAccount(
        "Иван", Currency.RUB, overdraft_limit=Decimal(100), withdrawal_fee=Decimal(25)
    )
    transfers = [
        Transaction(premium, recipient, Decimal(amount)) for amount in (60, 40, 1)
    ]
    for tx in transfers:
        queue.add(tx)
    assert processor.process_ready(queue) == transfers
    assert [tx.status for tx in transfers] == [
        TransactionStatus.COMPLETED,
        TransactionStatus.COMPLETED,
        TransactionStatus.FAILED,
    ]
    assert premium.balance == Decimal(-100) and recipient.balance == Decimal(150)


def test_failed_transfer_preserves_minimum_and_queue_continues(
    queue, recipient, processor
) -> None:
    savings = SavingsAccount(
        "Иван",
        Currency.RUB,
        Decimal(120),
        min_balance=Decimal(100),
        monthly_rate=Decimal("0.02"),
    )
    rejected = Transaction(savings, recipient, Decimal(21))
    accepted = Transaction(savings, recipient, Decimal(20))
    queue.add(rejected)
    queue.add(accepted)
    assert processor.process_ready(queue) == [rejected, accepted]
    assert rejected.status is TransactionStatus.FAILED
    assert accepted.status is TransactionStatus.COMPLETED
    assert savings.balance == Decimal(100) and recipient.balance == Decimal(70)


def test_night_rejection_preserves_queue(queue, sender, recipient) -> None:
    tx = Transaction(sender, recipient, Decimal(10))
    queue.add(tx)
    with patch("src.bank.datetime") as clock:
        clock.now.return_value = datetime(2026, 1, 1, 4, 59)
        with pytest.raises(InvalidOperationError):
            TransactionProcessor().process_ready(queue)
    assert len(queue) == 1 and tx.status is TransactionStatus.QUEUED
    assert tx.attempts == 0 and sender.balance == Decimal(1000)


@pytest.mark.parametrize(
    "rate", [0.5, Decimal(0), Decimal(-1), Decimal("NaN"), Decimal("Infinity")]
)
def test_invalid_rate(processor, rate) -> None:
    with pytest.raises(TransactionError):
        processor.set_rate(Currency.USD, Currency.RUB, rate)


def test_conversion_rounds_credit_and_charges_fee_in_source_currency(
    processor, queue, recipient
) -> None:
    sender = BankAccount("Иван", Currency.USD, Decimal(20))
    processor.set_rate(Currency.USD, Currency.RUB, Decimal("90.0005"))
    tx = Transaction(
        sender, recipient, Decimal(10), transaction_type=TransactionType.EXTERNAL
    )
    queue.add(tx)
    assert processor.process_ready(queue) == [tx]
    assert tx.status is TransactionStatus.COMPLETED
    assert tx.fee == Decimal("0.10")
    assert tx.credited_amount == Decimal("900.01")
    assert sender.balance == Decimal("9.90")
    assert recipient.balance == Decimal("950.01")


def test_reverse_rate_does_not_replace_missing_rate(processor, sender) -> None:
    recipient = BankAccount("Анна", Currency.USD)
    processor.set_rate(Currency.USD, Currency.RUB, Decimal(90))
    with pytest.raises(RateUnavailableError, match="Exchange rate unavailable"):
        processor._convert(Transaction(sender, recipient, Decimal(90)))


@pytest.mark.parametrize("attempt", [1, 2, 3, 4])
def test_retry_schedule(processor, attempt) -> None:
    now = datetime(2026, 1, 1, 12)
    expected = now + timedelta(seconds=30) if attempt < 3 else None
    assert processor._retry_at(attempt, now) == expected


def test_retry_keeps_transaction_and_does_not_double_charge(
    queue, processor, sender
) -> None:
    recipient = BankAccount("Анна", Currency.USD)
    tx = Transaction(sender, recipient, Decimal(100))
    queue.add(tx)
    later = tx.created_at + timedelta(seconds=30)
    with patch("src.transaction_processor.datetime") as clock:
        clock.now.return_value = tx.created_at
        assert processor.process_ready(queue) == [tx]
        assert tx.status is TransactionStatus.QUEUED and tx.attempts == 1
        assert tx.scheduled_at == later
        assert tx.failure_reason == "Exchange rate unavailable"
        assert tx.finished_at is None and len(queue) == 1
        assert sender.balance == Decimal(1000) and recipient.balance == 0
        processor.set_rate(Currency.RUB, Currency.USD, Decimal("0.01"))
        clock.now.return_value = later - timedelta(seconds=1)
        assert processor.process_ready(queue) == []
        clock.now.return_value = later
        assert processor.process_ready(queue) == [tx]
    assert tx.status is TransactionStatus.COMPLETED and tx.attempts == 2
    assert tx.failure_reason is None and len(queue) == 0
    assert sender.balance == Decimal(900) and recipient.balance == Decimal(1)


def test_missing_rate_fails_after_three_attempts(queue, processor, sender) -> None:
    recipient = BankAccount("Анна", Currency.USD)
    tx = Transaction(sender, recipient, Decimal(100))
    queue.add(tx)
    with patch("src.transaction_processor.datetime") as clock:
        for seconds in (0, 30, 60):
            clock.now.return_value = tx.created_at + timedelta(seconds=seconds)
            assert processor.process_ready(queue) == [tx]
    assert tx.status is TransactionStatus.FAILED and tx.attempts == 3
    assert tx.failure_reason == "Exchange rate unavailable"
    assert tx.finished_at is not None and len(queue) == 0
    assert sender.balance == Decimal(1000) and recipient.balance == 0
