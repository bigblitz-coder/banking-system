from decimal import Decimal

import pytest

from src.exceptions import (
    AccountClosedError,
    AccountFrozenError,
    AccountStatusValidationError,
    BalanceValidationError,
    CurrencyValidationError,
    InsufficientFundsError,
    InvalidOperationError,
    OwnerValidationError,
)
from src.models import AccountStatus, BankAccount, Currency


@pytest.fixture
def account() -> BankAccount:
    return BankAccount("Greg", Currency.RUB, Decimal(1000))


def test_new_account(account: BankAccount) -> None:
    other = BankAccount("  Alex  ", Currency.USD)
    assert other.owner == "Alex"
    assert other.balance == Decimal(0)
    assert other.status is AccountStatus.ACTIVE
    assert other.currency is Currency.USD
    assert other.account_id != account.account_id
    assert len(other.account_number) == 12
    assert other.account_number.isdigit()


@pytest.mark.parametrize("owner", ["", "  ", None, 123])
def test_invalid_owner(owner) -> None:
    with pytest.raises(OwnerValidationError):
        BankAccount(owner, Currency.RUB)


def test_currency_requires_enum() -> None:
    with pytest.raises(CurrencyValidationError):
        BankAccount("Greg", "RUB")


def test_status_requires_enum() -> None:
    with pytest.raises(AccountStatusValidationError):
        BankAccount("Greg", Currency.RUB, status="active")


@pytest.mark.parametrize(
    "balance",
    [Decimal(-1), Decimal("NaN"), Decimal("Infinity"), 100],
    ids=["negative", "nan", "infinity", "integer"],
)
def test_invalid_initial_balance(balance) -> None:
    with pytest.raises(BalanceValidationError):
        BankAccount("Greg", Currency.RUB, balance)


def test_deposit_and_withdraw(account: BankAccount) -> None:
    account_id = account.account_id
    account.deposit(Decimal("500.50"))
    assert account.balance == Decimal("1500.50")
    account.withdraw(Decimal("200.25"))
    assert account.balance == Decimal("1300.25")
    assert account.account_id == account_id


def test_withdraw_entire_balance(account: BankAccount) -> None:
    account.withdraw(account.balance)
    assert account.balance == Decimal(0)


def test_insufficient_funds_preserves_balance(account: BankAccount) -> None:
    with pytest.raises(InsufficientFundsError):
        account.withdraw(Decimal("1000.01"))
    assert account.balance == Decimal(1000)


@pytest.mark.parametrize("operation", [BankAccount.deposit, BankAccount.withdraw])
@pytest.mark.parametrize(
    ("status", "error"),
    [
        (AccountStatus.FROZEN, AccountFrozenError),
        (AccountStatus.CLOSED, AccountClosedError),
    ],
)
def test_blocked_account_rejects_operation(status, error, operation) -> None:
    account = BankAccount("Alex", Currency.RUB, Decimal(1000), status)
    with pytest.raises(error):
        operation(account, Decimal(100))
    assert account.balance == Decimal(1000)


@pytest.mark.parametrize("operation", [BankAccount.deposit, BankAccount.withdraw])
@pytest.mark.parametrize(
    "amount",
    [
        pytest.param(Decimal(0), id="zero"),
        pytest.param(Decimal(-1), id="negative"),
        pytest.param(Decimal("NaN"), id="nan"),
        pytest.param(Decimal("Infinity"), id="infinity"),
        pytest.param(Decimal("-Infinity"), id="negative-infinity"),
        True,
        1.5,
        "10",
        None,
    ],
)
def test_invalid_amount_preserves_balance(
    account: BankAccount, operation, amount
) -> None:
    with pytest.raises(InvalidOperationError):
        operation(account, amount)
    assert account.balance == Decimal(1000)


def test_account_info_masks_number(account: BankAccount) -> None:
    number = account.account_number
    info = account.get_account_info()
    assert info == str(account)
    assert f"****{number[-4:]}" in info
    assert number not in info
    assert "Bank Account" in info
    assert "Greg" in info
    assert "Active" in info
    assert "1000.00" in info
    assert "RUB" in info
