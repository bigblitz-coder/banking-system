from decimal import Decimal
from typing import override

from .base import AccountStatus, BankAccount, Currency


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
