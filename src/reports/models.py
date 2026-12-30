from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from src.accounts import Currency
from src.audit import RiskFactor, RiskLevel
from src.exceptions import CurrencyValidationError
from src.transactions import TransactionStatus


@dataclass(frozen=True, slots=True)
class TransactionStats:
    total: int
    attempts: int
    completed: int
    failed: int
    suspicious: int


@dataclass(frozen=True, slots=True)
class ClientBalance:
    full_name: str
    balance_rub: Decimal


@dataclass(frozen=True, slots=True)
class BankReport:
    client_count: int
    account_count: int
    accounts_by_status: dict[str, int]
    accounts_by_type: dict[str, int]
    transactions: TransactionStats
    fees_by_currency: dict[str, Decimal]
    balances_by_currency: dict[str, Decimal]
    ranking: tuple[ClientBalance, ...]


@dataclass(frozen=True, slots=True)
class AccountSummary:
    number: str
    account_type: str
    status: str
    balance: Decimal
    currency: str


@dataclass(frozen=True, slots=True)
class ClientOperation:
    number: int
    transaction_id: UUID
    timestamp: datetime
    account: str
    counterparty: str
    incoming: bool
    amount: Decimal
    currency: str
    status: TransactionStatus
    fee: Decimal = Decimal(0)
    risk: RiskLevel | None = None
    factors: tuple[RiskFactor, ...] = ()


@dataclass(frozen=True, slots=True)
class BalancePoint:
    timestamp: datetime
    balance_rub: Decimal


@dataclass(frozen=True, slots=True)
class ClientReport:
    full_name: str
    accounts: tuple[AccountSummary, ...]
    history: tuple[ClientOperation, ...]
    received_by_currency: dict[str, Decimal]
    debited_by_currency: dict[str, Decimal]
    fees_by_currency: dict[str, Decimal]
    risk_counts: dict[str, int]
    balance_history: tuple[BalancePoint, ...]

    @property
    def net_by_currency(self) -> dict[str, Decimal]:
        return {
            currency.value: self.net_change(currency)
            for currency in Currency
            if currency.value in self.received_by_currency
            or currency.value in self.debited_by_currency
        }

    def net_change(self, currency: Currency) -> Decimal:
        if not isinstance(currency, Currency):
            raise CurrencyValidationError("Currency must be an instance of Currency")
        received = self.received_by_currency.get(currency.value, Decimal(0))
        debited = self.debited_by_currency.get(currency.value, Decimal(0))
        return received - debited


@dataclass(frozen=True, slots=True)
class ClientRisk:
    full_name: str
    low: int
    medium: int
    high: int


@dataclass(frozen=True, slots=True)
class BlockedTransfer:
    number: int
    transaction_id: UUID
    timestamp: datetime
    full_name: str
    amount: Decimal
    currency: str
    factors: tuple[RiskFactor, ...]


@dataclass(frozen=True, slots=True)
class RiskReport:
    risk_counts: dict[str, int]
    factor_counts: dict[str, int]
    blocked: tuple[BlockedTransfer, ...]
    clients: tuple[ClientRisk, ...]
    error_counts: dict[str, int]


type Report = BankReport | ClientReport | RiskReport
