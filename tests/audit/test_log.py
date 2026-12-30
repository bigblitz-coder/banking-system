import json
from collections import Counter
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

import pytest

from src.accounts import BankAccount, Currency
from src.audit import AuditLevel, AuditLog, RiskFactor, RiskLevel
from src.demos.audit import demo_audit
from src.transactions import Transaction, TransactionStatus
from src.transactions.processor import TransactionProcessor
from src.transactions.queue import TransactionQueue


def test_retry_preserves_each_attempt_but_profile_counts_one_transfer(
    customer, clocks, noon: datetime
) -> None:
    bank, client = customer
    creation, processing = clocks
    sender = bank.open_account(
        client.client_id, BankAccount, Currency.RUB, Decimal(500)
    )
    recipient = BankAccount("Анна", Currency.USD)
    creation.now.return_value = noon.replace(hour=2)
    tx = Transaction(sender, recipient, Decimal(100))
    queue = TransactionQueue()
    queue.add(tx)
    TransactionProcessor().process_ready(queue)
    processing.now.return_value = noon + timedelta(seconds=29)
    processor = TransactionProcessor()
    assert processor.process_ready(queue) == []
    processor.set_rate(Currency.RUB, Currency.USD, Decimal("0.01"))
    processing.now.return_value = noon + timedelta(seconds=30)
    assert processor.process_ready(queue) == [tx]
    audit = bank.audit_log
    first, second = audit.filter(client_id=client.client_id)
    assert first.attempt == 1 and first.status is TransactionStatus.QUEUED
    assert (
        first.error == "Exchange rate unavailable" and first.level is AuditLevel.WARNING
    )
    assert second.attempt == 2 and second.status is TransactionStatus.COMPLETED
    assert second.error is None
    assert audit.error_statistics() == {"Exchange rate unavailable": 1}
    assert audit.suspicious_transactions() == [second]
    assert audit.client_risk_profile(client.client_id) == {
        RiskLevel.LOW: 0,
        RiskLevel.MEDIUM: 1,
        RiskLevel.HIGH: 0,
    }


def test_profile_groups_accounts_by_client_and_json_excludes_personal_data(
    customer, tmp_path: Path, noon: datetime
) -> None:
    bank, client = customer
    recipient = BankAccount("Анна", Currency.RUB)
    for number in ("000000000001", "000000000002"):
        sender = bank.open_account(
            client.client_id,
            BankAccount,
            Currency.RUB,
            Decimal(500),
            account_number=number,
        )
        queue = TransactionQueue()
        queue.add(Transaction(sender, recipient, Decimal("100.05")))
        TransactionProcessor().process_ready(queue)
    audit = bank.audit_log
    assert audit.client_risk_profile(client.client_id) == {
        RiskLevel.LOW: 1,
        RiskLevel.MEDIUM: 1,
        RiskLevel.HIGH: 0,
    }
    assert sum(audit.client_risk_profile(uuid4()).values()) == 0
    first, second = audit.filter(status=TransactionStatus.COMPLETED)
    assert first.factors == (RiskFactor.NEW_RECIPIENT,)
    assert second.factors == ()
    assert audit.filter(level=AuditLevel.INFO, status=TransactionStatus.COMPLETED) == [
        second
    ]
    path = tmp_path / "audit.json"
    audit.save(path)
    audit.save(path)
    text = path.read_text(encoding="utf-8")
    rows = json.loads(text)
    assert len(rows) == 2
    assert {row["client_id"] for row in rows} == {str(client.client_id)}
    assert len({row["sender_id"] for row in rows}) == 2
    assert rows[0]["timestamp"] == noon.isoformat()
    assert rows[0]["amount"] == "100.05" and rows[0]["currency"] == "RUB"
    for private in (
        client.last_name,
        client.email,
        client.phone,
        *client.account_numbers,
        recipient.owner,
        recipient.account_number,
    ):
        assert private not in text


def test_empty_audit_log(tmp_path: Path) -> None:
    audit = AuditLog()
    assert audit.filter() == audit.suspicious_transactions() == []
    stats = audit.error_statistics()
    assert isinstance(stats, Counter) and not stats
    path = tmp_path / "audit.json"
    audit.save(path)
    assert json.loads(path.read_text(encoding="utf-8")) == []


def test_audit_demo(capsys: pytest.CaptureFixture[str]) -> None:
    audit = demo_audit()
    output = capsys.readouterr().out
    assert "100000.00 RUB: failed, risk: high, factors: large_amount" in output
    assert "250.00 RUB: completed, risk: low" in output
    assert "100.00 RUB: failed, risk: high, factors: frequent" in output
    assert "Risk profile: low: 1, medium: 3, high: 2" in output
    assert "Transaction blocked due to high risk: 2" in output
    assert "Account is frozen: 1" in output
    assert len(audit.filter()) == 6
    errors = [entry.error for entry in audit.filter(level=AuditLevel.ERROR)]
    assert "Transaction blocked due to high risk" in errors
    assert "Account is frozen" in errors
    assert audit.error_statistics() == {
        "Transaction blocked due to high risk": 2,
        "Account is frozen": 1,
    }
