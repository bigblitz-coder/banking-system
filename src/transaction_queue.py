from datetime import datetime
from uuid import UUID

from src.exceptions import TransactionError
from src.transactions import Transaction


class TransactionQueue:
    def __init__(self) -> None:
        self._pending: dict[UUID, Transaction] = {}

    def __len__(self) -> int:
        return len(self._pending)

    def add(self, transaction: Transaction) -> None:
        if not isinstance(transaction, Transaction):
            raise TransactionError("Transaction must be an instance of Transaction")
        if transaction.transaction_id in self._pending:
            raise TransactionError("Transaction is already queued")
        transaction._enqueue()
        self._pending[transaction.transaction_id] = transaction

    def cancel(self, transaction_id: UUID) -> None:
        transaction = self._pending.pop(transaction_id, None)
        if transaction is None:
            raise TransactionError("Transaction not found in queue")
        transaction._cancel()

    def next_ready(self, now: datetime) -> Transaction | None:
        transactions = (
            trx for trx in self._pending.values() if trx.scheduled_at <= now
        )
        return max(transactions, key=lambda trx: trx.priority.value, default=None)

    def _remove(self, transaction: Transaction) -> None:
        del self._pending[transaction.transaction_id]
