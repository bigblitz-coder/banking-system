from datetime import UTC, datetime
from decimal import Decimal
from unittest.mock import patch
from uuid import UUID

import pytest

from src.accounts import Currency
from src.exceptions import InvalidOperationError, TransactionError
from src.transactions import (
    Transaction,
    TransactionPriority,
    TransactionStatus,
    TransactionType,
)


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
    with patch("src.transactions.models.uuid4") as generate_id:
        with pytest.raises(error):
            tx.__init__(**data)
        generate_id.assert_not_called()
    assert vars(tx) == {}


def test_reject_transfer_to_same_account(sender) -> None:
    with pytest.raises(TransactionError):
        Transaction(sender, sender, Decimal(1))
