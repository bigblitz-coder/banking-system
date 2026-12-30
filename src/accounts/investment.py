from decimal import ROUND_HALF_UP, Decimal
from enum import Enum
from typing import override

from src.exceptions import InsufficientFundsError, InvalidOperationError

from .base import AccountStatus, BankAccount, Currency


class AssetType(Enum):
    STOCKS = "stocks"
    BONDS = "bonds"
    ETF = "etf"


class InvestmentAccount(BankAccount):
    def __init__(
        self,
        owner: str,
        currency: Currency,
        balance: Decimal = Decimal(0),
        status: AccountStatus = AccountStatus.ACTIVE,
        account_number: str | None = None,
    ) -> None:
        super().__init__(owner, currency, balance, status, account_number)
        self._portfolio = {asset: Decimal(0) for asset in AssetType}

    @override
    def __str__(self) -> str:
        return f"{super().__str__()} | Portfolio value: {self.portfolio_value:.2f}"

    @property
    def portfolio(self) -> dict[AssetType, Decimal]:
        return self._portfolio.copy()

    @property
    def portfolio_value(self) -> Decimal:
        return sum(self._portfolio.values(), Decimal(0))

    @override
    def withdraw(self, amount: Decimal) -> None:
        self._withdraw(amount, error_message="Insufficient uninvested funds")

    def invest(self, asset: AssetType, amount: Decimal) -> None:
        self._check_status()
        if not isinstance(asset, AssetType):
            raise InvalidOperationError("Asset must be an instance of AssetType")

        self._validate_amount(amount)
        if self.available_balance < amount:
            raise InsufficientFundsError("Insufficient uninvested funds")
        self._balance -= amount
        self._portfolio[asset] += amount

    def project_yearly_growth(
        self,
        growth_rates: dict[AssetType, Decimal],
    ) -> Decimal:
        self._check_status()
        if not isinstance(growth_rates, dict):
            raise InvalidOperationError("Growth rates must be a dictionary")

        for asset, rate in growth_rates.items():
            if not isinstance(asset, AssetType):
                raise InvalidOperationError("Asset must be an instance of AssetType")

            if not isinstance(rate, Decimal):
                raise InvalidOperationError("Growth rate must be a Decimal")

            if not rate.is_finite():
                raise InvalidOperationError("Growth rate must be finite")

        for asset, amount in self._portfolio.items():
            if amount > 0 and asset not in growth_rates:
                raise InvalidOperationError(f"Growth rate is required for {asset.name}")

        total = sum(
            (
                amount * growth_rates[asset]
                for asset, amount in self._portfolio.items()
                if amount > 0
            ),
            Decimal(0),
        )

        return total.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    @override
    def get_account_info(self) -> str:
        return f"{self} | Total assets: {self.balance + self.portfolio_value:.2f}"

    @override
    def _check_can_close(self) -> None:
        super()._check_can_close()
        if self.portfolio_value != Decimal(0):
            raise InvalidOperationError("Portfolio must be empty to close the account")
