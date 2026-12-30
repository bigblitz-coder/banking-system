from decimal import Decimal

import pytest

from src.accounts import AccountStatus, Currency, PremiumAccount, SavingsAccount
from src.exceptions import (
    AccountClosedError,
    AccountFrozenError,
    InsufficientFundsError,
    InvalidOperationError,
)


def savings(status: AccountStatus = AccountStatus.ACTIVE) -> SavingsAccount:
    return SavingsAccount(
        "Bob",
        Currency.RUB,
        Decimal(52000),
        status,
        min_balance=Decimal(2000),
        monthly_rate=Decimal("0.02"),
    )


def premium(status: AccountStatus = AccountStatus.ACTIVE) -> PremiumAccount:
    return PremiumAccount(
        "Eva",
        Currency.RUB,
        Decimal(1000),
        status,
        overdraft_limit=Decimal(500),
        withdrawal_fee=Decimal(25),
    )


def test_savings_preserves_minimum_without_fee() -> None:
    account = savings()
    assert account.available_balance == Decimal(50000)
    with pytest.raises(InvalidOperationError):
        account.withdraw(Decimal("50000.01"))
    account.withdraw(Decimal(50000))
    with pytest.raises(InsufficientFundsError):
        account.withdraw(Decimal("0.01"))
    assert account.balance == account.min_balance
    assert account.available_balance == Decimal(0)
    assert "Monthly rate: 2.00%" in str(account)
    assert "Available for withdrawal: 0.00" in account.get_account_info()


def test_savings_requires_initial_minimum() -> None:
    with pytest.raises(InsufficientFundsError):
        SavingsAccount(
            "Bob",
            Currency.RUB,
            Decimal(99),
            min_balance=Decimal(100),
            monthly_rate=Decimal("0.01"),
        )


def test_interest_is_rounded_and_capitalized_each_month() -> None:
    account = SavingsAccount(
        "Bob",
        Currency.RUB,
        Decimal("100.50"),
        min_balance=Decimal(100),
        monthly_rate=Decimal("0.01"),
    )
    account.apply_monthly_interest()
    assert account.balance == Decimal("101.51")
    account.apply_monthly_interest()
    assert account.balance == Decimal("102.53")


def test_fixed_fee_counts_towards_overdraft() -> None:
    account = premium()
    assert account.available_balance == Decimal(1500)
    with pytest.raises(InsufficientFundsError):
        account.withdraw(Decimal("1475.01"))
    assert account.balance == Decimal(1000)
    account.withdraw(Decimal(1475))
    assert account.balance == Decimal(-500)
    assert "Withdrawal fee: 25.00" in str(account)
    assert "Available including overdraft: 0.00" in account.get_account_info()
    account.deposit(Decimal(500))
    assert account.balance == Decimal(0)
    assert account.available_balance == Decimal(500)


def test_premium_limit_excludes_fixed_fee() -> None:
    account = premium()
    account.deposit(Decimal(150000))
    with pytest.raises(InvalidOperationError):
        account.withdraw(Decimal("150000.01"))
    account.withdraw(Decimal(150000))
    assert account.balance == Decimal(975)


@pytest.mark.parametrize("invalid", [Decimal(0), Decimal(-1), Decimal("NaN"), 1])
@pytest.mark.parametrize(
    ("field", "label"),
    [("min_balance", "Minimum balance"), ("monthly_rate", "Monthly rate")],
)
def test_invalid_savings_terms(field: str, label: str, invalid) -> None:
    terms = {"min_balance": Decimal(100), "monthly_rate": Decimal("0.02")}
    terms[field] = invalid
    with pytest.raises(InvalidOperationError, match=f"^{label} must be "):
        SavingsAccount(
            "Bob",
            Currency.RUB,
            Decimal(1000),
            min_balance=terms["min_balance"],
            monthly_rate=terms["monthly_rate"],
        )


@pytest.mark.parametrize("invalid", [Decimal(0), Decimal(-1), Decimal("NaN"), 1])
@pytest.mark.parametrize(
    ("field", "label"),
    [("overdraft_limit", "Overdraft limit"), ("withdrawal_fee", "Withdrawal fee")],
)
def test_invalid_premium_terms(field: str, label: str, invalid) -> None:
    terms = {"overdraft_limit": Decimal(500), "withdrawal_fee": Decimal(25)}
    terms[field] = invalid
    with pytest.raises(InvalidOperationError, match=f"^{label} must be "):
        PremiumAccount(
            "Eva",
            Currency.RUB,
            overdraft_limit=terms["overdraft_limit"],
            withdrawal_fee=terms["withdrawal_fee"],
        )


@pytest.mark.parametrize(
    ("status", "error"),
    [
        (AccountStatus.FROZEN, AccountFrozenError),
        (AccountStatus.CLOSED, AccountClosedError),
    ],
)
def test_inactive_accounts(status: AccountStatus, error) -> None:
    deposit = savings(status)
    with pytest.raises(error):
        deposit.apply_monthly_interest()
    assert deposit.balance == Decimal(52000)
    for account in (deposit, premium(status)):
        assert account.available_balance == Decimal(0)
        balance = account.balance
        with pytest.raises(error):
            account.withdraw(Decimal(1))
        assert account.balance == balance
