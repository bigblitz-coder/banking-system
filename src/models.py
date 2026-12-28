import re
from abc import ABC, abstractmethod
from decimal import Decimal
from enum import Enum
from uuid import UUID, uuid4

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


class AbstractAccount(ABC):
    def __init__(
        self,
        owner: str,
        currency: Currency,
        balance: Decimal = Decimal(0),
        status: AccountStatus = AccountStatus.ACTIVE,
    ) -> None:
        if not isinstance(owner, str):
            raise OwnerValidationError("owner must be a string")
        if not owner.strip():
            raise OwnerValidationError(owner, "owner must not be empty")
        self._owner = owner.strip()

        if not isinstance(currency, Currency):
            raise CurrencyValidationError(
                currency, "currency must be an instance of Currency"
            )
        self._currency = currency

        if not isinstance(balance, Decimal):
            raise BalanceValidationError(balance, "balance must be a decimal number")
        if not balance.is_finite():
            raise BalanceValidationError(
                balance, "balance must be a finite decimal number"
            )
        self._balance = balance

        if not isinstance(status, AccountStatus):
            raise AccountStatusValidationError(
                status, "status must be an instance of AccountStatus"
            )
        self._status = status
        self._account_id = uuid4()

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
        return str(self._account_id.int)[-12:]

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

    def _check_status(self) -> None:
        if self.status == AccountStatus.CLOSED:
            raise AccountClosedError(self.status)
        if self.status == AccountStatus.FROZEN:
            raise AccountFrozenError(self.status)

    @staticmethod
    def _validate_amount(amount: Decimal) -> None:
        if not isinstance(amount, Decimal):
            raise InvalidOperationError("Amount must be a Decimal")
        if not amount.is_finite():
            raise InvalidOperationError("Amount must be finite")
        if amount <= 0:
            raise InvalidOperationError("Amount must be positive")


class BankAccount(AbstractAccount):
    def __init__(
        self,
        owner: str,
        currency: Currency,
        balance: Decimal = Decimal(0),
        status: AccountStatus = AccountStatus.ACTIVE,
    ) -> None:
        super().__init__(owner, currency, balance, status)
        if self._balance < Decimal(0):
            raise BalanceValidationError(self._balance, "balance must be non-negative")

    def deposit(self, amount: Decimal) -> None:
        self._check_status()
        self._validate_amount(amount)

        self._balance = self._balance + amount

    def withdraw(self, amount: Decimal) -> None:
        self._check_status()
        self._validate_amount(amount)

        if self._balance < amount:
            raise InsufficientFundsError()
        self._balance -= amount

    def get_account_info(self) -> str:
        return str(self)
