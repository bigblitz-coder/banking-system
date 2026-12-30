import re
from abc import ABC, abstractmethod
from decimal import ROUND_HALF_UP, Decimal
from enum import Enum
from typing import TYPE_CHECKING, override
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

if TYPE_CHECKING:
    from src.bank import Bank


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
        self._bank: Bank | None = None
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
            f"Account number: {self.masked_number} | "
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
    def masked_number(self) -> str:
        return f"****{self.account_number[-4:]}"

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
