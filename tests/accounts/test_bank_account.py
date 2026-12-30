from decimal import Decimal
from unittest.mock import patch

import pytest

from src.accounts import (
    AccountStatus,
    BankAccount,
    Currency,
    InvestmentAccount,
    PremiumAccount,
    SavingsAccount,
)
from src.exceptions import (
    AccountClosedError,
    AccountFrozenError,
    AccountNumberValidationError,
    AccountStatusValidationError,
    BalanceValidationError,
    CurrencyValidationError,
    InsufficientFundsError,
    InvalidOperationError,
    OwnerValidationError,
)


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
    assert other.account_number == str(other.account_id.int)[-12:]


def test_none_generates_account_number() -> None:
    account = BankAccount("Greg", Currency.RUB, account_number=None)
    assert account.account_number == str(account.account_id.int)[-12:]


@pytest.mark.parametrize(
    ("account_type", "terms"),
    [
        (BankAccount, {}),
        (
            SavingsAccount,
            {"min_balance": Decimal(100), "monthly_rate": Decimal("0.02")},
        ),
        (
            PremiumAccount,
            {"overdraft_limit": Decimal(500), "withdrawal_fee": Decimal(25)},
        ),
        (InvestmentAccount, {}),
    ],
)
def test_custom_account_number(account_type, terms) -> None:
    number = "001234567890"
    account = account_type(
        "Greg", Currency.RUB, Decimal(1000), account_number=number, **terms
    )
    assert account.account_number == number
    assert account.account_id.version == 4
    info = account.get_account_info()
    assert "Account number: ****7890" in info
    assert number not in info


@pytest.mark.parametrize(
    "number",
    [
        "",
        " " * 12,
        123456789012,
        "12345678901",
        "1234567890123",
        "12345678901A",
        "１" * 12,
    ],
)
def test_invalid_account_number(number) -> None:
    with pytest.raises(AccountNumberValidationError):
        BankAccount("Greg", Currency.RUB, account_number=number)


@pytest.mark.parametrize(
    ("account_type", "terms", "error"),
    [
        (BankAccount, {"balance": Decimal(-1)}, BalanceValidationError),
        (InvestmentAccount, {"account_number": ""}, AccountNumberValidationError),
        (
            SavingsAccount,
            {
                "balance": Decimal(99),
                "min_balance": Decimal(100),
                "monthly_rate": Decimal("0.01"),
            },
            InsufficientFundsError,
        ),
        (
            PremiumAccount,
            {"overdraft_limit": Decimal(500), "withdrawal_fee": Decimal(0)},
            InvalidOperationError,
        ),
    ],
)
def test_invalid_account_does_not_generate_id(account_type, terms, error) -> None:
    with patch("src.accounts.base.uuid4") as generate_id:
        with pytest.raises(error):
            account_type("Greg", Currency.RUB, **terms)
        generate_id.assert_not_called()


@pytest.mark.parametrize("owner", ["", "  ", None, 123])
def test_invalid_owner(owner) -> None:
    with pytest.raises(OwnerValidationError):
        BankAccount(owner, Currency.RUB)


@pytest.mark.parametrize("currency", ["RUB", None])
def test_currency_requires_enum(currency) -> None:
    with pytest.raises(
        CurrencyValidationError, match="^Currency must be an instance of Currency$"
    ):
        BankAccount("Greg", currency)


@pytest.mark.parametrize("status", ["active", None])
def test_status_requires_enum(status) -> None:
    with pytest.raises(AccountStatusValidationError):
        BankAccount("Greg", Currency.RUB, status=status)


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
    assert account.balance == Decimal("1280.22")
    assert account.account_id == account_id


def test_withdraw_exact_balance_including_fee(account: BankAccount) -> None:
    account.deposit(Decimal(100))
    account.withdraw(Decimal(1000))
    assert account.balance == Decimal(0)


@pytest.mark.parametrize("amount", [Decimal(1000), Decimal("1000.01")])
def test_insufficient_funds_preserves_balance(
    account: BankAccount, amount: Decimal
) -> None:
    with pytest.raises(InsufficientFundsError):
        account.withdraw(amount)
    assert account.balance == Decimal(1000)


def test_withdrawal_limit_excludes_fee() -> None:
    account = BankAccount("Greg", Currency.RUB, Decimal(60000))
    with pytest.raises(InvalidOperationError):
        account.withdraw(Decimal("50000.01"))
    account.withdraw(Decimal(50000))
    assert account.balance == Decimal(5000)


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
    assert account.available_balance == Decimal(0)
    with pytest.raises(error):
        operation(account, Decimal(100))
    assert account.balance == Decimal(1000)


def test_unfreeze_restores_access(account: BankAccount) -> None:
    account._freeze()
    account._unfreeze()
    assert account.status is AccountStatus.ACTIVE
    assert account.available_balance == Decimal(1000)
    account.deposit(Decimal(100))
    assert account.balance == Decimal(1100)


@pytest.mark.parametrize(
    ("status", "error"),
    [
        (AccountStatus.ACTIVE, InvalidOperationError),
        (AccountStatus.CLOSED, AccountClosedError),
    ],
)
def test_unfreeze_rejects_non_frozen_account(status, error) -> None:
    account = BankAccount("Alex", Currency.RUB, Decimal(1000), status)
    with pytest.raises(error):
        account._unfreeze()
    assert account.status is status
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
