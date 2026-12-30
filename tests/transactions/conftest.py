from datetime import datetime
from decimal import Decimal
from unittest.mock import patch

import pytest

from src.accounts import BankAccount, Currency
from src.transactions.processor import TransactionProcessor
from src.transactions.queue import TransactionQueue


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
    with patch("src.bank.service.datetime") as clock:
        clock.now.return_value = datetime(2026, 1, 1, 12)
        yield TransactionProcessor()
