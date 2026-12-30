from decimal import Decimal

import pytest

from src.accounts import AccountStatus, AssetType, Currency, InvestmentAccount
from src.exceptions import (
    AccountClosedError,
    AccountFrozenError,
    InsufficientFundsError,
    InvalidOperationError,
)


@pytest.fixture
def account() -> InvestmentAccount:
    return InvestmentAccount("Dan", Currency.RUB, Decimal(100000))


def test_invest_accumulates_without_fee_or_withdrawal_limit(
    account: InvestmentAccount,
) -> None:
    account.invest(AssetType.STOCKS, Decimal(60000))
    account.invest(AssetType.STOCKS, Decimal(40000))
    assert account.balance == Decimal(0)
    assert account.portfolio[AssetType.STOCKS] == Decimal(100000)
    assert account.portfolio_value == Decimal(100000)


def test_portfolio_is_private_to_each_account(account: InvestmentAccount) -> None:
    other = InvestmentAccount("Anna", Currency.RUB)
    account.invest(AssetType.ETF, Decimal(500))
    snapshot = account.portfolio
    snapshot[AssetType.ETF] = Decimal(0)
    assert account.portfolio[AssetType.ETF] == Decimal(500)
    assert other.portfolio == {asset: Decimal(0) for asset in AssetType}


@pytest.mark.parametrize(
    ("asset", "amount", "error"),
    [
        ("stocks", Decimal(1), InvalidOperationError),
        (AssetType.ETF, Decimal(0), InvalidOperationError),
        (AssetType.ETF, Decimal(-1), InvalidOperationError),
        (AssetType.BONDS, Decimal("Infinity"), InvalidOperationError),
        (AssetType.BONDS, 1, InvalidOperationError),
        (AssetType.STOCKS, Decimal("100000.01"), InsufficientFundsError),
    ],
)
def test_rejected_investment_preserves_account(
    account: InvestmentAccount, asset, amount, error
) -> None:
    with pytest.raises(error):
        account.invest(asset, amount)
    assert account.balance == Decimal(100000)
    assert account.portfolio_value == Decimal(0)


def test_withdrawal_uses_only_free_cash(account: InvestmentAccount) -> None:
    account.invest(AssetType.BONDS, Decimal(40000))
    before = account.portfolio
    with pytest.raises(InvalidOperationError):
        account.withdraw(Decimal("50000.01"))
    account.withdraw(Decimal(50000))
    with pytest.raises(InsufficientFundsError):
        account.withdraw(Decimal(5000))
    assert account.balance == Decimal(5000)
    assert account.portfolio == before
    assert "Portfolio value: 40000.00" in str(account)
    assert "Total assets: 45000.00" in account.get_account_info()


def test_growth_does_not_change_holdings(account: InvestmentAccount) -> None:
    account.invest(AssetType.STOCKS, Decimal(30000))
    account.invest(AssetType.BONDS, Decimal(20000))
    account.invest(AssetType.ETF, Decimal(10000))
    before = account.portfolio
    rates = {
        AssetType.STOCKS: Decimal("0.10"),
        AssetType.BONDS: Decimal("0.04"),
        AssetType.ETF: Decimal("0.07"),
    }
    assert account.project_yearly_growth(rates) == Decimal("4500.00")
    assert account.balance == Decimal(40000)
    assert account.portfolio == before


def test_round_growth_once_after_summing(account: InvestmentAccount) -> None:
    account.invest(AssetType.STOCKS, Decimal("0.02"))
    account.invest(AssetType.ETF, Decimal("0.03"))
    rates = {AssetType.STOCKS: Decimal("0.10"), AssetType.ETF: Decimal("0.10")}
    assert account.project_yearly_growth(rates) == Decimal("0.01")


def test_rates_only_required_for_invested_assets(account: InvestmentAccount) -> None:
    assert str(account.project_yearly_growth({})) == "0.00"
    account.invest(AssetType.ETF, Decimal(10000))
    for rate, expected in [("0", "0.00"), ("-0.05", "-500.00")]:
        growth = account.project_yearly_growth({AssetType.ETF: Decimal(rate)})
        assert growth == Decimal(expected)


@pytest.mark.parametrize(
    "rates",
    [
        [],
        {},
        {AssetType.ETF: Decimal("0.07"), "stocks": Decimal("0.10")},
        {AssetType.ETF: 0.07},
        {AssetType.ETF: Decimal("NaN")},
        {AssetType.ETF: Decimal("Infinity")},
    ],
)
def test_invalid_rates(account: InvestmentAccount, rates) -> None:
    account.invest(AssetType.ETF, Decimal(100))
    with pytest.raises(InvalidOperationError):
        account.project_yearly_growth(rates)
    assert account.balance == Decimal(99900)
    assert account.portfolio_value == Decimal(100)


@pytest.mark.parametrize(
    ("status", "error"),
    [
        (AccountStatus.FROZEN, AccountFrozenError),
        (AccountStatus.CLOSED, AccountClosedError),
    ],
)
def test_inactive_investment_account(status: AccountStatus, error) -> None:
    account = InvestmentAccount("Dan", Currency.RUB, Decimal(100), status)
    assert account.available_balance == Decimal(0)
    with pytest.raises(error):
        account.invest(AssetType.ETF, Decimal(1))
    with pytest.raises(error):
        account.project_yearly_growth({})
    with pytest.raises(error):
        account.withdraw(Decimal(1))
    assert account.balance == Decimal(100)
    assert account.portfolio_value == Decimal(0)
