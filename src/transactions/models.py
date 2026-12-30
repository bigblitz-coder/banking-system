from datetime import datetime
from decimal import Decimal
from enum import Enum
from uuid import UUID, uuid4

from src import clock
from src.accounts import BankAccount, Currency
from src.exceptions import TransactionError


class TransactionType(Enum):
    INTERNAL = "internal"
    EXTERNAL = "external"


class TransactionPriority(Enum):
    LOW = 1
    NORMAL = 2
    HIGH = 3


class TransactionStatus(Enum):
    CREATED = "created"
    QUEUED = "queued"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class Transaction:
    def __init__(
        self,
        sender: BankAccount,
        recipient: BankAccount,
        amount: Decimal,
        *,
        transaction_type: TransactionType = TransactionType.INTERNAL,
        priority: TransactionPriority = TransactionPriority.NORMAL,
        scheduled_at: datetime | None = None,
    ) -> None:
        if not isinstance(sender, BankAccount):
            raise TransactionError("Sender must be a bank account")
        if not isinstance(recipient, BankAccount):
            raise TransactionError("Recipient must be a bank account")
        if sender.account_id == recipient.account_id:
            raise TransactionError("Sender and recipient accounts must be different")
        BankAccount._validate_amount(amount)
        if not isinstance(transaction_type, TransactionType):
            raise TransactionError(
                "Transaction type must be an instance of TransactionType"
            )
        if not isinstance(priority, TransactionPriority):
            raise TransactionError(
                "Priority must be an instance of TransactionPriority"
            )
        if scheduled_at is not None and (
            not isinstance(scheduled_at, datetime) or scheduled_at.tzinfo is not None
        ):
            raise TransactionError(
                "Scheduled time must be a local datetime without a time zone"
            )

        self._transaction_id = uuid4()
        self._transaction_type = transaction_type
        self._sender = sender
        self._recipient = recipient
        self._amount = amount
        self._priority = priority
        self._created_at = clock.now()
        self._scheduled_at = scheduled_at or self._created_at
        self._finished_at: datetime | None = None
        self._status = TransactionStatus.CREATED
        self._fee = Decimal(0)
        self._credited_amount = Decimal(0)
        self._attempts = 0
        self._failure_reason: str | None = None

    @property
    def transaction_id(self) -> UUID:
        return self._transaction_id

    @property
    def transaction_type(self) -> TransactionType:
        return self._transaction_type

    @property
    def sender(self) -> BankAccount:
        return self._sender

    @property
    def recipient(self) -> BankAccount:
        return self._recipient

    @property
    def amount(self) -> Decimal:
        return self._amount

    @property
    def currency(self) -> Currency:
        return self.sender.currency

    @property
    def priority(self) -> TransactionPriority:
        return self._priority

    @property
    def created_at(self) -> datetime:
        return self._created_at

    @property
    def scheduled_at(self) -> datetime:
        return self._scheduled_at

    @property
    def finished_at(self) -> datetime | None:
        return self._finished_at

    @property
    def status(self) -> TransactionStatus:
        return self._status

    @property
    def fee(self) -> Decimal:
        return self._fee

    @property
    def credited_amount(self) -> Decimal:
        return self._credited_amount

    @property
    def attempts(self) -> int:
        return self._attempts

    @property
    def failure_reason(self) -> str | None:
        return self._failure_reason

    def _enqueue(self) -> None:
        if self.status is not TransactionStatus.CREATED:
            raise TransactionError("Only new transactions can be queued")
        self._status = TransactionStatus.QUEUED

    def _cancel(self) -> None:
        self._status = TransactionStatus.CANCELLED
        self._finished_at = clock.now()

    def _complete(self, fee: Decimal, credited_amount: Decimal) -> None:
        self._attempts += 1
        self._fee = fee
        self._credited_amount = credited_amount
        self._failure_reason = None
        self._status = TransactionStatus.COMPLETED
        self._finished_at = clock.now()

    def _record_failure(self, reason: str, retry_at: datetime | None) -> None:
        self._attempts += 1
        self._failure_reason = reason
        if retry_at is not None:
            self._scheduled_at = retry_at
            return
        self._status = TransactionStatus.FAILED
        self._finished_at = clock.now()
