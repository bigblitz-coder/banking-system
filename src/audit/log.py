import json
from collections import Counter
from dataclasses import asdict, dataclass
from datetime import datetime
from decimal import Decimal
from enum import Enum
from pathlib import Path
from uuid import UUID

from src.accounts import Currency
from src.transactions import Transaction, TransactionStatus


class AuditLevel(Enum):
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"


class RiskLevel(Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class RiskFactor(Enum):
    LARGE_AMOUNT = "large_amount"
    FREQUENT = "frequent"
    NEW_RECIPIENT = "new_recipient"
    NIGHT = "night"


@dataclass(frozen=True, slots=True)
class AuditEntry:
    timestamp: datetime
    level: AuditLevel
    transaction_id: UUID
    client_id: UUID | None
    sender_id: UUID
    recipient_id: UUID
    amount: Decimal
    currency: Currency
    attempt: int
    status: TransactionStatus
    risk: RiskLevel
    factors: tuple[RiskFactor, ...]
    error: str | None


class AuditLog:
    def __init__(self) -> None:
        self._entries: list[AuditEntry] = []

    def filter(
        self,
        *,
        client_id: UUID | None = None,
        sender_id: UUID | None = None,
        level: AuditLevel | None = None,
        risk: RiskLevel | None = None,
        status: TransactionStatus | None = None,
        since: datetime | None = None,
    ) -> list[AuditEntry]:
        return [
            entry
            for entry in self._entries
            if (client_id is None or entry.client_id == client_id)
            and (sender_id is None or entry.sender_id == sender_id)
            and (level is None or entry.level is level)
            and (risk is None or entry.risk is risk)
            and (status is None or entry.status is status)
            and (since is None or entry.timestamp >= since)
        ]

    def save(self, path: Path) -> None:
        data = [asdict(entry) for entry in self._entries]
        text = json.dumps(data, default=self._serialize, ensure_ascii=False, indent=2)
        path.write_text(text + "\n", encoding="utf-8")

    def suspicious_transactions(self) -> list[AuditEntry]:
        return [entry for entry in self._latest() if entry.risk is not RiskLevel.LOW]

    def client_risk_profile(self, client_id: UUID) -> dict[RiskLevel, int]:
        profile = {risk: 0 for risk in RiskLevel}
        for entry in self._latest():
            if entry.client_id == client_id:
                profile[entry.risk] += 1
        return profile

    def error_statistics(self) -> Counter[str]:
        return Counter(
            entry.error for entry in self._entries if entry.error is not None
        )

    def _latest(self) -> list[AuditEntry]:
        latest = {entry.transaction_id: entry for entry in self._entries}
        return list(latest.values())

    def _record(
        self,
        transaction: Transaction,
        client_id: UUID | None,
        now: datetime,
        risk: RiskLevel,
        factors: tuple[RiskFactor, ...],
    ) -> None:
        level = AuditLevel.INFO
        if transaction.status is TransactionStatus.FAILED:
            level = AuditLevel.ERROR
        elif transaction.failure_reason or risk is RiskLevel.MEDIUM:
            level = AuditLevel.WARNING
        self._entries.append(
            AuditEntry(
                timestamp=now,
                level=level,
                transaction_id=transaction.transaction_id,
                client_id=client_id,
                sender_id=transaction.sender.account_id,
                recipient_id=transaction.recipient.account_id,
                amount=transaction.amount,
                currency=transaction.currency,
                attempt=transaction.attempts,
                status=transaction.status,
                risk=risk,
                factors=factors,
                error=transaction.failure_reason,
            )
        )

    @staticmethod
    def _serialize(value: object) -> str:
        if isinstance(value, Enum):
            return value.value
        if isinstance(value, datetime):
            return value.isoformat()
        if isinstance(value, (UUID, Decimal)):
            return str(value)
        raise TypeError(f"Cannot serialize {type(value).__name__}")
