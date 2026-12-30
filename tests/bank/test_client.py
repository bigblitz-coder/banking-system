import logging
from datetime import date
from hashlib import pbkdf2_hmac
from unittest.mock import patch
from uuid import UUID

import pytest

from src.bank import Client, ClientStatus
from src.exceptions import (
    ClientAgeValidationError,
    ClientContactValidationError,
    ClientNameValidationError,
    ClientPasswordValidationError,
    ClientStatusValidationError,
)


@pytest.fixture
def details() -> dict:
    return {
        "last_name": " Иванов ",
        "first_name": " Иван ",
        "birth_date": date(1990, 5, 15),
        "phone": " +79991234567 ",
        "email": " ivan@example.org ",
        "password": "Учебный пример 42!",
    }


def test_client_details_and_account_numbers(details: dict) -> None:
    client = Client(**details, patronymic=" Иванович ")
    other = Client(**details)
    assert isinstance(client.client_id, UUID)
    assert client.client_id != other.client_id
    assert client.full_name == "Иванов Иван Иванович"
    assert other.full_name == "Иванов Иван"
    assert client.phone == "+79991234567"
    assert client.email == "ivan@example.org"
    assert client.status is ClientStatus.ACTIVE

    number = "001234567890"
    client._add_account_number(number)
    client._add_account_number(number)
    client.account_numbers.clear()
    assert client.account_numbers == [number]
    assert other.account_numbers == []
    client._remove_account_number(number)
    client._remove_account_number(number)
    assert client.account_numbers == []


def test_client_turns_eighteen_on_birthday(details: dict) -> None:
    class TestDate(date):
        @classmethod
        def today(cls) -> date:
            return today

    details["birth_date"] = TestDate(2008, 5, 15)
    with patch("src.bank.client.date", TestDate):
        today = date(2026, 5, 14)
        with pytest.raises(ClientAgeValidationError):
            Client(**details)
        today = date(2026, 5, 15)
        client = Client(**details)
        assert client.age == 18
        today = date(2027, 5, 15)
        assert client.age == 19


@pytest.mark.parametrize(
    ("field", "value", "error"),
    [
        ("first_name", "  ", ClientNameValidationError),
        ("last_name", 42, ClientNameValidationError),
        ("patronymic", "", ClientNameValidationError),
        ("birth_date", "1990-05-15", ClientAgeValidationError),
        ("phone", "79991234567", ClientContactValidationError),
        ("phone", "+123456789", ClientContactValidationError),
        ("phone", "+1234567890123456", ClientContactValidationError),
        ("email", "ivan@@example.org", ClientContactValidationError),
        ("email", None, ClientContactValidationError),
        ("status", "active", ClientStatusValidationError),
        ("password", "я" * 14, ClientPasswordValidationError),
        ("password", None, ClientPasswordValidationError),
    ],
)
def test_invalid_client(details: dict, field: str, value, error) -> None:
    details[field] = value
    client = Client.__new__(Client)
    with patch("src.bank.client.uuid4") as generate_id:
        with pytest.raises(error):
            client.__init__(**details)
        generate_id.assert_not_called()
    assert vars(client) == {}


def test_client_stores_salt_and_hash_without_plaintext(details: dict) -> None:
    client = Client(**details)
    password = details["password"]
    assert password not in vars(client).values()
    assert password.encode() not in vars(client).values()
    assert len(client._salt) == 16
    assert client._password_hash == Client._hash_password(password, client._salt)


def test_hash_password_returns_pbkdf2_bytes() -> None:
    password = "Учебный пример 42!"
    salt = b"0123456789abcdef"
    expected = pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 600_000)
    assert Client._hash_password(password, salt) == expected


@pytest.mark.parametrize("password", [None, b"x" * 15, "я" * 14])
def test_invalid_password_rejected_before_hashing(password) -> None:
    with (
        patch("src.bank.client.token_bytes") as generate_salt,
        patch.object(Client, "_hash_password") as hash_password,
    ):
        with pytest.raises(ClientPasswordValidationError):
            Client._prepare_password(password)
        generate_salt.assert_not_called()
        hash_password.assert_not_called()


def test_prepare_password_uses_fresh_salt() -> None:
    password = "я" * 15
    salt, digest = Client._prepare_password(password)
    other_salt, other_digest = Client._prepare_password(password)
    assert isinstance(salt, bytes) and len(salt) == 16
    assert digest == Client._hash_password(password, salt)
    assert salt != other_salt
    assert digest != other_digest


def test_verify_password_uses_saved_salt(details: dict) -> None:
    client = Client(**details)
    password = details["password"]
    with patch("src.bank.client.token_bytes") as generate_salt:
        assert client._verify_password(password) is True
        assert client._verify_password(password + "!") is False
        generate_salt.assert_not_called()
    assert client.failed_login_attempts == 0


@pytest.mark.parametrize("value", [None, 42, b"not a string"])
def test_verify_password_rejects_non_string(details: dict, value) -> None:
    client = Client(**details)
    assert client._verify_password(value) is False


def test_three_consecutive_failures_block_client(details: dict, caplog) -> None:
    client = Client(**details)
    client._register_failed_login()
    client._reset_failed_login_attempts()
    assert client.failed_login_attempts == 0
    for attempt in (1, 2):
        client._register_failed_login()
        assert client.failed_login_attempts == attempt
        assert client.status is ClientStatus.ACTIVE
    assert not caplog.records
    client._register_failed_login()
    assert client.failed_login_attempts == 3
    assert client.status is ClientStatus.BLOCKED
    assert caplog.records[-1].levelno == logging.WARNING
    assert str(client.client_id) in caplog.text
    assert client.phone not in caplog.text and client.email not in caplog.text
    client._reset_failed_login_attempts()
    assert client.status is ClientStatus.BLOCKED
