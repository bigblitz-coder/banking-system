import logging
from datetime import datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal, DecimalException

from src.accounts import Currency
from src.bank import Bank
from src.exceptions import (
    AccountError,
    RateUnavailableError,
    TransactionError,
)
from src.transaction_queue import TransactionQueue
from src.transactions import Transaction, TransactionStatus, TransactionType


class TransactionProcessor:
    EXTERNAL_FEE_RATE = Decimal("0.01")
    MAX_ATTEMPTS = 3
    RETRY_DELAY = timedelta(seconds=30)

    def __init__(self) -> None:
        self._rates: dict[tuple[Currency, Currency], Decimal] = {}

    def set_rate(self, source: Currency, target: Currency, rate: Decimal) -> None:
        if not isinstance(source, Currency) or not isinstance(target, Currency):
            raise TransactionError("Source and target must be instances of Currency")
        if source is target:
            raise TransactionError("Source and target currencies must be different")
        if not isinstance(rate, Decimal) or not rate.is_finite() or rate <= 0:
            raise TransactionError("Exchange rate must be a positive finite Decimal")
        self._rates[source, target] = rate

    def process_ready(self, queue: TransactionQueue) -> list[Transaction]:
        Bank._check_operation_time()
        now = datetime.now()
        processed = []
        while queue:
            transaction = queue.next_ready(now)
            if transaction is None:
                break
            self._process(transaction, now)
            if transaction.status is not TransactionStatus.QUEUED:
                queue._remove(transaction)
            processed.append(transaction)
        return processed

    def _process(self, transaction: Transaction, now: datetime) -> None:
        try:
            fee = self._calculate_fee(transaction)
            credit = self._convert(transaction)
            transaction.sender._transfer_to(
                transaction.recipient, transaction.amount + fee, credit
            )
        except (AccountError, TransactionError, DecimalException) as error:
            retry_at = None
            if isinstance(error, RateUnavailableError):
                retry_at = self._retry_at(transaction.attempts + 1, now)
                if retry_at is not None and retry_at <= now:
                    raise TransactionError(
                        "Retry time must be in the future"
                    ) from error
            transaction._record_failure(str(error), retry_at)
            logging.getLogger(__name__).warning(
                "Transaction %s failed on attempt %d: %s",
                transaction.transaction_id,
                transaction.attempts,
                error,
            )
        else:
            transaction._complete(fee, credit)

    def _calculate_fee(self, transaction: Transaction) -> Decimal:
        if transaction.transaction_type is TransactionType.INTERNAL:
            return Decimal(0)
        fee = transaction.amount * self.EXTERNAL_FEE_RATE
        return fee.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    def _convert(self, transaction: Transaction) -> Decimal:
        if transaction.currency is transaction.recipient.currency:
            return transaction.amount
        rate = self._rates.get((transaction.currency, transaction.recipient.currency))
        if rate is None:
            raise RateUnavailableError("Exchange rate unavailable")

        return (rate * transaction.amount).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )

    def _retry_at(self, attempt: int, now: datetime) -> datetime | None:
        if attempt >= self.MAX_ATTEMPTS:
            return None
        return now + self.RETRY_DELAY
