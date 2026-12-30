from datetime import datetime, timedelta
from decimal import Decimal
from typing import ClassVar
from uuid import UUID

from src.accounts import Currency
from src.transactions import Transaction

from .log import AuditEntry, RiskFactor, RiskLevel


class RiskAnalyzer:
    LARGE_AMOUNTS: ClassVar[dict[Currency, Decimal]] = {
        Currency.RUB: Decimal(100000),
        Currency.USD: Decimal(1000),
        Currency.EUR: Decimal(1000),
        Currency.KZT: Decimal(500000),
        Currency.CNY: Decimal(8000),
    }
    WINDOW = timedelta(minutes=1)
    MAX_TRANSFERS = 3

    def analyze(
        self, transaction: Transaction, history: list[AuditEntry], now: datetime
    ) -> tuple[RiskLevel, tuple[RiskFactor, ...]]:
        factors: list[RiskFactor] = []
        if transaction.amount >= self.LARGE_AMOUNTS[transaction.currency]:
            factors.append(RiskFactor.LARGE_AMOUNT)
        if transaction.created_at.hour < 5:
            factors.append(RiskFactor.NIGHT)
        factors.extend(
            self._history_factors(history, transaction.recipient.account_id, now)
        )

        if RiskFactor.LARGE_AMOUNT in factors or RiskFactor.FREQUENT in factors:
            return RiskLevel.HIGH, tuple(factors)
        if factors:
            return RiskLevel.MEDIUM, tuple(factors)
        return RiskLevel.LOW, ()

    def _history_factors(
        self, history: list[AuditEntry], recipient_id: UUID, now: datetime
    ) -> list[RiskFactor]:
        factors: list[RiskFactor] = []
        if not any(entry.recipient_id == recipient_id for entry in history):
            factors.append(RiskFactor.NEW_RECIPIENT)
        if (
            sum(1 for entry in history if (now - self.WINDOW) < entry.timestamp <= now)
            >= self.MAX_TRANSFERS
        ):
            factors.append(RiskFactor.FREQUENT)
        return factors
