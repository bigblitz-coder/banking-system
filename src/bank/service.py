from datetime import time
from decimal import Decimal
from uuid import UUID

from src import clock
from src.accounts import AccountStatus, BankAccount, Currency
from src.audit import AuditLog
from src.exceptions import (
    AccountError,
    ClientError,
    CurrencyValidationError,
    InvalidOperationError,
)

from .client import Client, ClientStatus


class Bank:
    def __init__(self) -> None:
        self._clients: dict[UUID, Client] = {}
        self._accounts: dict[str, BankAccount] = {}
        self._account_owners: dict[str, UUID] = {}
        self._audit_log = AuditLog()

    @property
    def audit_log(self) -> AuditLog:
        return self._audit_log

    @property
    def client_count(self) -> int:
        return len(self._clients)

    @property
    def account_count(self) -> int:
        return len(self._accounts)

    @property
    def accounts(self) -> tuple[BankAccount, ...]:
        return tuple(self._accounts.values())

    def add_client(self, client: Client) -> None:
        self._check_operation_time()
        if not isinstance(client, Client):
            raise ClientError("Client must be an instance of Client")
        if client.client_id in self._clients:
            raise ClientError("Client already exists")
        self._clients[client.client_id] = client

    def authenticate_client(self, client_id: UUID, password: str) -> bool:
        self._check_operation_time()
        client = self._clients.get(client_id)
        if client is None or client.status is ClientStatus.BLOCKED:
            return False
        if not client._verify_password(password):
            client._register_failed_login()
            return False
        client._reset_failed_login_attempts()
        return True

    def open_account(
        self,
        client_id: UUID,
        account_type: type[BankAccount],
        currency: Currency,
        balance: Decimal = Decimal(0),
        *,
        status: AccountStatus = AccountStatus.ACTIVE,
        account_number: str | None = None,
        **kwargs: Decimal,
    ) -> BankAccount:
        self._check_operation_time()
        client = self._get_active_client(client_id)
        if not isinstance(account_type, type):
            raise InvalidOperationError("Account type must be a class")
        if not issubclass(account_type, BankAccount):
            raise InvalidOperationError(
                "Account type must be BankAccount or a subclass"
            )
        account = account_type(
            client.full_name,
            currency,
            balance,
            status=status,
            account_number=account_number,
            **kwargs,
        )

        if account.status is not AccountStatus.ACTIVE:
            raise InvalidOperationError("New accounts must be active")
        if account.account_number in self._accounts:
            raise AccountError("Account number already exists")
        account._bank = self
        self._accounts[account.account_number] = account
        self._account_owners[account.account_number] = client_id
        client._add_account_number(account.account_number)
        return account

    def close_account(self, account_number: str) -> Decimal:
        self._check_operation_time()
        account = self._get_account(account_number)
        client = self._get_active_client(self._account_owners[account_number])
        payout = account._close()
        client._remove_account_number(account_number)
        return payout

    def freeze_account(self, account_number: str) -> None:
        self._check_operation_time()
        self._get_account(account_number)._freeze()

    def unfreeze_account(self, account_number: str) -> None:
        self._check_operation_time()
        self._get_account(account_number)._unfreeze()

    def search_accounts(self, status: AccountStatus) -> list[BankAccount]:
        return [
            account for account in self._accounts.values() if status == account.status
        ]

    def get_total_balance(
        self, currency: Currency = Currency.RUB, *, client_id: UUID | None = None
    ) -> Decimal:
        if not isinstance(currency, Currency):
            raise CurrencyValidationError("Currency must be an instance of Currency")
        if client_id is not None:
            self._get_client(client_id)

        total = Decimal(0)
        for number, account in self._accounts.items():
            if client_id is not None and self._account_owners[number] != client_id:
                continue
            if (
                account.currency is currency
                and account.status is not AccountStatus.CLOSED
            ):
                total += account.balance
        return total

    def get_clients_ranking(self, currency: Currency = Currency.RUB) -> list[Client]:
        return sorted(
            self._clients.values(),
            key=lambda client: self.get_total_balance(
                currency, client_id=client.client_id
            ),
            reverse=True,
        )

    def _get_client(self, client_id: UUID) -> Client:
        client = self._clients.get(client_id)
        if client is None:
            raise ClientError("Client not found")
        return client

    def _get_active_client(self, client_id: UUID) -> Client:
        client = self._get_client(client_id)
        if client.status is ClientStatus.BLOCKED:
            raise ClientError("Client is blocked")
        return client

    def _get_account(self, account_number: str) -> BankAccount:
        account = self._accounts.get(account_number)
        if account is None:
            raise AccountError("Account not found")
        return account

    @staticmethod
    def _check_operation_time() -> None:
        if time(0, 0) <= clock.now().time() < time(5, 0):
            raise InvalidOperationError("Service is unavailable from 00:00 to 05:00")
