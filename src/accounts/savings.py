from decimal import ROUND_HALF_UP, Decimal
from typing import override

from src.exceptions import InsufficientFundsError, InvalidOperationError

from .base import AccountStatus, BankAccount, Currency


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
