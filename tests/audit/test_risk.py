from dataclasses import FrozenInstanceError
from datetime import datetime, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest

from src.accounts import BankAccount, Currency
from src.audit import AuditLevel, RiskFactor, RiskLevel
from src.transactions import Transaction, TransactionStatus, TransactionType
from src.transactions.processor import TransactionProcessor
from src.transactions.queue import TransactionQueue


def test_new_recipient_is_checked_against_all_successful_transfers() -> None:
    sender = BankAccount("Иван", Currency.RUB, Decimal(100))
    anna = BankAccount("Анна", Currency.RUB)
    oleg = BankAccount("Олег", Currency.RUB)
    queue = TransactionQueue()
    for recipient in (anna, oleg, anna):
        queue.add(Transaction(sender, recipient, Decimal(10)))
    processor = TransactionProcessor()
    processor.process_ready(queue)
    entries = processor.standalone_log.filter()
    assert [entry.factors for entry in entries] == [
        (RiskFactor.NEW_RECIPIENT,),
        (RiskFactor.NEW_RECIPIENT,),
        (),
    ]


@pytest.mark.parametrize(
    ("seconds", "expected"),
    [(59, TransactionStatus.FAILED), (60, TransactionStatus.COMPLETED)],
)
def test_frequency_window_across_client_accounts(
    customer, clocks, noon: datetime, seconds, expected
) -> None:
    bank, client = customer
    _, processing = clocks
    first = bank.open_account(client.client_id, BankAccount, Currency.RUB, Decimal(100))
    second = bank.open_account(
        client.client_id, BankAccount, Currency.RUB, Decimal(100)
    )
    anna = BankAccount("Анна", Currency.RUB)
    oleg = BankAccount("Олег", Currency.RUB)
    queue = TransactionQueue()
    queue.add(Transaction(first, anna, Decimal(10)))
    TransactionProcessor().process_ready(queue)

    processing.now.return_value = noon + timedelta(seconds=seconds)
    queue.add(Transaction(second, anna, Decimal(10)))
    queue.add(Transaction(second, anna, Decimal(10)))
    fourth = Transaction(second, oleg, Decimal(10))
    queue.add(fourth)
    TransactionProcessor().process_ready(queue)

    assert anna.balance == Decimal(30)
    assert fourth.status is expected
    entry = bank.audit_log.filter()[-1]
    assert RiskFactor.NEW_RECIPIENT in entry.factors
    if expected is TransactionStatus.FAILED:
        assert RiskFactor.FREQUENT in entry.factors and entry.risk is RiskLevel.HIGH
        assert second.balance == Decimal(80) and oleg.balance == 0
    else:
        assert (
            RiskFactor.FREQUENT not in entry.factors and entry.risk is RiskLevel.MEDIUM
        )
        assert second.balance == Decimal(70) and oleg.balance == Decimal(10)


def test_bank_blocks_high_risk_before_debit_and_continues(
    customer, noon: datetime
) -> None:
    bank, client = customer
    sender = bank.open_account(
        client.client_id, BankAccount, Currency.RUB, Decimal(200000)
    )
    recipient = BankAccount("Анна", Currency.RUB)
    blocked = Transaction(
        sender, recipient, Decimal(100000), transaction_type=TransactionType.EXTERNAL
    )
    normal = Transaction(sender, recipient, Decimal(100))
    queue = TransactionQueue()
    queue.add(blocked)
    queue.add(normal)
    processor = TransactionProcessor()
    assert processor.process_ready(queue) == [blocked, normal]
    assert not queue and processor.standalone_log.filter() == []
    assert blocked.status is TransactionStatus.FAILED
    assert blocked.attempts == 1 and blocked.fee == blocked.credited_amount == 0
    assert normal.status is TransactionStatus.COMPLETED
    assert sender.balance == Decimal(199900) and recipient.balance == Decimal(100)
    audit = bank.audit_log
    failures = audit.filter(
        client_id=client.client_id, level=AuditLevel.ERROR, risk=RiskLevel.HIGH
    )
    assert len(failures) == 1
    entry = failures[0]
    assert entry.transaction_id == blocked.transaction_id
    assert entry in audit.suspicious_transactions()
    assert entry.error == "Transaction blocked due to high risk"
    assert RiskFactor.LARGE_AMOUNT in entry.factors
    assert (
        RiskFactor.NEW_RECIPIENT
        in audit.filter(status=TransactionStatus.COMPLETED)[0].factors
    )
    assert audit.filter(client_id=uuid4()) == []
    assert audit.filter(since=noon + timedelta(seconds=1)) == []
    assert len(audit.filter(since=noon)) == 2
    failures.clear()
    assert len(audit.filter()) == 2
    with pytest.raises(FrozenInstanceError):
        entry.error = None


@pytest.mark.parametrize(
    ("currency", "limit"),
    [
        (Currency.RUB, 100000),
        (Currency.USD, 1000),
        (Currency.EUR, 1000),
        (Currency.KZT, 500000),
        (Currency.CNY, 8000),
    ],
)
def test_large_amount_threshold_is_inclusive(currency, limit) -> None:
    sender = BankAccount("Иван", currency, Decimal(limit * 3))
    recipient = BankAccount("Анна", currency)
    queue = TransactionQueue()
    for amount in (
        Decimal(limit) - Decimal("0.01"),
        Decimal(limit),
        Decimal(limit + 1),
    ):
        queue.add(Transaction(sender, recipient, amount))
    processor = TransactionProcessor()
    processor.process_ready(queue)
    entries = processor.standalone_log.filter(sender_id=sender.account_id)
    assert [entry.risk is RiskLevel.HIGH for entry in entries] == [False, True, True]
    assert recipient.balance == Decimal(limit) - Decimal("0.01")


@pytest.mark.parametrize(
    ("hour", "minute", "night"), [(0, 0, True), (4, 59, True), (5, 0, False)]
)
def test_night_risk_uses_creation_time_even_when_processed_at_noon(
    clocks, noon: datetime, hour, minute, night
) -> None:
    creation, _ = clocks
    creation.now.return_value = noon.replace(hour=hour, minute=minute)
    sender = BankAccount("Иван", Currency.RUB, Decimal(100))
    recipient = BankAccount("Анна", Currency.RUB)
    queue = TransactionQueue()
    queue.add(Transaction(sender, recipient, Decimal(10)))
    queue.add(Transaction(sender, recipient, Decimal(20)))
    processor = TransactionProcessor()
    processor.process_ready(queue)
    entry = processor.standalone_log.filter()[1]
    assert entry.timestamp == noon and entry.status is TransactionStatus.COMPLETED
    assert (RiskFactor.NIGHT in entry.factors) is night
    assert entry.risk is (RiskLevel.MEDIUM if night else RiskLevel.LOW)
    assert entry.level is (AuditLevel.WARNING if night else AuditLevel.INFO)
