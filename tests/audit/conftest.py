from datetime import date, datetime
from unittest.mock import patch

import pytest

from src.bank import Bank, Client


@pytest.fixture
def noon() -> datetime:
    return datetime(2026, 1, 1, 12)


@pytest.fixture(autouse=True)
def clocks(noon: datetime):
    with (
        patch("src.bank.service.datetime") as bank,
        patch("src.transactions.models.datetime") as creation,
        patch("src.transactions.processor.datetime") as processing,
    ):
        bank.now.return_value = noon
        creation.now.return_value = noon
        processing.now.return_value = noon
        yield creation, processing


@pytest.fixture
def customer() -> tuple[Bank, Client]:
    bank = Bank()
    client = Client(
        "Иванов",
        "Иван",
        date(1990, 1, 1),
        "+79991234567",
        "ivan@example.org",
        password="Test password for audit",
    )
    bank.add_client(client)
    return bank, client
