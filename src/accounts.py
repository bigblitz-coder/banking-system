import re
from abc import ABC, abstractmethod
from decimal import ROUND_HALF_UP, Decimal
from enum import Enum
from typing import override
from uuid import UUID, uuid4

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


class AccountStatus(Enum):
    ACTIVE = "active"
    FROZEN = "frozen"
    CLOSED = "closed"


class Currency(Enum):
    USD = "USD"
    EUR = "EUR"
    RUB = "RUB"
    KZT = "KZT"
    CNY = "CNY"


class AssetType(Enum):
    STOCKS = "stocks"
    BONDS = "bonds"
    ETF = "etf"


class AbstractAccount(ABC):
    def __init__(
        self,
        owner: str,
        currency: Currency,
        balance: Decimal = Decimal(0),
        status: AccountStatus = AccountStatus.ACTIVE,
        account_number: str | None = None,
    ) -> None:
        if not isinstance(owner, str):
            raise OwnerValidationError("Account owner must be a string")
        owner = owner.strip()
        if not owner:
            raise OwnerValidationError("Account owner must not be empty")

        if not isinstance(currency, Currency):
            raise CurrencyValidationError("Currency must be an instance of Currency")

        self._validate_initial_balance(balance)

        if not isinstance(status, AccountStatus):
            raise AccountStatusValidationError(
                "Account status must be an instance of AccountStatus"
            )

        if account_number is not None:
            if not isinstance(account_number, str):
                raise AccountNumberValidationError("Account number must be a string")
            if not re.fullmatch(r"[0-9]{12}", account_number):
                raise AccountNumberValidationError(
                    "Account number must contain exactly 12 digits"
                )

        self._owner = owner
        self._currency = currency
        self._balance = balance
        self._status = status
        self._account_id = uuid4()
        self._account_number = (
            account_number
            if account_number is not None
            else str(self._account_id.int)[-12:]
        )

    def __str__(self) -> str:
        account_type = re.sub(r"(?<!^)(?=[A-Z])", " ", type(self).__name__)
        return (
            f"Account type: {account_type} | "
            f"Client name: {self.owner} | "
            f"Account number: ****{self.account_number[-4:]} | "
            f"Status: {self.status.value.capitalize()} | "
            f"Balance: {self.balance:.2f} | "
            f"Currency: {self.currency.value}"
        )

    @property
    def account_id(self) -> UUID:
        return self._account_id

    @property
    def account_number(self) -> str:
        return self._account_number

    @property
    def owner(self) -> str:
        return self._owner

    @property
    def balance(self) -> Decimal:
        return self._balance

    @property
    def status(self) -> AccountStatus:
        return self._status

    @property
    def currency(self) -> Currency:
        return self._currency

    @abstractmethod
    def deposit(self, amount: Decimal) -> None:
        pass

    @abstractmethod
    def withdraw(self, amount: Decimal) -> None:
        pass

    @abstractmethod
    def get_account_info(self) -> str:
        pass

    def _freeze(self) -> None:
        self._check_status()
        self._status = AccountStatus.FROZEN

    def _unfreeze(self) -> None:
        if self.status is AccountStatus.CLOSED:
            raise AccountClosedError("Account is closed")
        if self.status is not AccountStatus.FROZEN:
            raise InvalidOperationError("Account is not frozen")
        self._status = AccountStatus.ACTIVE

    def _check_status(self) -> None:
        if self.status is AccountStatus.CLOSED:
            raise AccountClosedError("Account is closed")
        if self.status is AccountStatus.FROZEN:
            raise AccountFrozenError("Account is frozen")

    @staticmethod
    def _validate_initial_balance(balance: Decimal) -> None:
        if not isinstance(balance, Decimal):
            raise BalanceValidationError("Initial balance must be a Decimal")
        if not balance.is_finite():
            raise BalanceValidationError("Initial balance must be finite")
        if balance < 0:
            raise BalanceValidationError("Initial balance must be non-negative")

    @staticmethod
    def _validate_amount(amount: Decimal, *, field: str = "Amount") -> None:
        if not isinstance(amount, Decimal):
            raise InvalidOperationError(f"{field} must be a Decimal")
        if not amount.is_finite():
            raise InvalidOperationError(f"{field} must be finite")
        if amount <= 0:
            raise InvalidOperationError(f"{field} must be positive")


class BankAccount(AbstractAccount):
    WITHDRAWAL_LIMIT = Decimal(50000)
    WITHDRAWAL_FEE_RATE = Decimal("0.10")

    @property
    def available_balance(self) -> Decimal:
        if self.status is not AccountStatus.ACTIVE:
            return Decimal(0)
        return self.balance

    @override
    def deposit(self, amount: Decimal) -> None:
        self._check_status()
        self._validate_amount(amount)

        self._balance = self._balance + amount

    @override
    def withdraw(self, amount: Decimal) -> None:
        self._withdraw(amount, error_message="Insufficient funds")

    @override
    def get_account_info(self) -> str:
        return str(self)

    def _transfer_to(
        self, recipient: "BankAccount", debit: Decimal, credit: Decimal
    ) -> None:
        self._check_status()
        recipient._check_status()
        self._validate_amount(debit)
        self._validate_amount(credit)
        if debit > self.available_balance:
            raise InsufficientFundsError("Insufficient funds for transfer")

        self._balance, recipient._balance = (
            self.balance - debit,
            recipient.balance + credit,
        )

    def _withdraw(
        self,
        amount: Decimal,
        *,
        error_message: str,
    ) -> None:
        self._check_status()
        self._validate_amount(amount)
        self._check_limit(amount)
        total = amount + self._calculate_withdrawal_fee(amount)

        if total > self.available_balance:
            raise InsufficientFundsError(error_message)
        self._balance -= total

    def _check_limit(self, amount: Decimal) -> None:
        if amount > self.WITHDRAWAL_LIMIT:
            raise InvalidOperationError("Withdrawal exceeds the per-transaction limit")

    def _calculate_withdrawal_fee(self, amount: Decimal) -> Decimal:
        fee = amount * self.WITHDRAWAL_FEE_RATE
        return fee.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    def _close(self) -> Decimal:
        self._check_can_close()
        payout = self._balance
        self._balance = Decimal(0)
        self._status = AccountStatus.CLOSED
        return payout

    def _check_can_close(self) -> None:
        self._check_status()
        if self.balance != Decimal(0):
            raise InvalidOperationError("Balance must be zero to close the account")


class SavingsAccount(BankAccount):
    WITHDRAWAL_FEE_RATE = Decimal(0)

    def __init__(
        self,
        owner: str,
        currency: Currency,
        balance: Decimal,
        status: AccountStatus = AccountStatus.ACTIVE,
        account_number: str | None = None,
        *,
        min_balance: Decimal,
        monthly_rate: Decimal,
    ) -> None:
        self._validate_initial_balance(balance)
        self._validate_amount(min_balance, field="Minimum balance")
        self._validate_amount(monthly_rate, field="Monthly rate")
        if balance < min_balance:
            raise InsufficientFundsError("Initial balance is below the minimum balance")

        super().__init__(owner, currency, balance, status, account_number)
        self._min_balance = min_balance
        self._monthly_rate = monthly_rate

    @override
    def __str__(self) -> str:
        return (
            f"{super().__str__()} | "
            f"Minimal balance: {self._min_balance:.2f} | "
            f"Monthly rate: {self.monthly_rate:.2%}"
        )

    @property
    def min_balance(self) -> Decimal:
        return self._min_balance

    @property
    def monthly_rate(self) -> Decimal:
        return self._monthly_rate

    @property
    @override
    def available_balance(self) -> Decimal:
        if self.status is not AccountStatus.ACTIVE:
            return Decimal(0)
        return self.balance - self._min_balance

    @override
    def withdraw(self, amount: Decimal) -> None:
        self._withdraw(
            amount,
            error_message="Withdrawal would reduce the balance below the minimum",
        )

    def apply_monthly_interest(self) -> None:
        self._check_status()
        interest = self.balance * self._monthly_rate
        self._balance += interest.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    @override
    def get_account_info(self) -> str:
        return f"{self} | Available for withdrawal: {self.available_balance:.2f}"

    @override
    def _check_can_close(self) -> None:
        self._check_status()
        if self.balance != self.min_balance:
            raise InvalidOperationError(
                "Balance must equal the minimum balance to close the account"
            )


class PremiumAccount(BankAccount):
    WITHDRAWAL_LIMIT = Decimal(150000)

    def __init__(
        self,
        owner: str,
        currency: Currency,
        balance: Decimal = Decimal(0),
        status: AccountStatus = AccountStatus.ACTIVE,
        account_number: str | None = None,
        *,
        overdraft_limit: Decimal,
        withdrawal_fee: Decimal,
    ) -> None:
        self._validate_amount(overdraft_limit, field="Overdraft limit")
        self._validate_amount(withdrawal_fee, field="Withdrawal fee")

        super().__init__(owner, currency, balance, status, account_number)
        self._overdraft_limit = overdraft_limit
        self._withdrawal_fee = withdrawal_fee

    @override
    def __str__(self) -> str:
        return (
            f"{super().__str__()} | "
            f"Overdraft limit: {self._overdraft_limit:.2f} | "
            f"Withdrawal fee: {self._withdrawal_fee:.2f} | "
            f"Withdrawal limit: {self.WITHDRAWAL_LIMIT:.2f}"
        )

    @property
    def overdraft_limit(self) -> Decimal:
        return self._overdraft_limit

    @property
    def withdrawal_fee(self) -> Decimal:
        return self._withdrawal_fee

    @property
    @override
    def available_balance(self) -> Decimal:
        if self.status is not AccountStatus.ACTIVE:
            return Decimal(0)
        return self.balance + self.overdraft_limit

    @override
    def withdraw(self, amount: Decimal) -> None:
        self._withdraw(
            amount, error_message="Withdrawal would exceed the overdraft limit"
        )

    @override
    def get_account_info(self) -> str:
        return f"{self} | Available including overdraft: {self.available_balance:.2f}"

    @override
    def _calculate_withdrawal_fee(self, amount: Decimal) -> Decimal:
        return self._withdrawal_fee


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
