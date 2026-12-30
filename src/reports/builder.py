from collections import Counter, defaultdict
from decimal import Decimal
from pathlib import Path
from uuid import UUID

from src import clock
from src.accounts import AccountStatus, Currency
from src.audit import RiskFactor, RiskLevel
from src.bank import Bank
from src.serialization import write_json
from src.transactions import Transaction, TransactionStatus

from .export import report_data, write_csv
from .models import (
    AccountSummary,
    BalancePoint,
    BankReport,
    BlockedTransfer,
    ClientBalance,
    ClientOperation,
    ClientReport,
    ClientRisk,
    Report,
    RiskReport,
    TransactionStats,
)


class ReportBuilder:
    def __init__(self, bank: Bank, transactions: list[Transaction]) -> None:
        if not isinstance(bank, Bank):
            raise TypeError("Bank must be an instance of Bank")
        if not isinstance(transactions, list) or not all(
            isinstance(tx, Transaction) for tx in transactions
        ):
            raise TypeError("Transactions must be a list of Transaction instances")
        if any(tx.sender._bank is not bank for tx in transactions):
            raise ValueError("All sender accounts must belong to this bank")

        self._bank = bank
        self._transactions = {tx.transaction_id: tx for tx in transactions}
        self._numbers = {
            tx_id: number for number, tx_id in enumerate(self._transactions, start=1)
        }
        self._history: defaultdict[UUID, list[BalancePoint]] = defaultdict(list)

    def transaction_number(self, transaction: Transaction) -> int:
        return self._numbers[transaction.transaction_id]

    def record_balance(self, client_id: UUID) -> None:
        balance = self._bank.get_total_balance(client_id=client_id)
        self._history[client_id].append(BalancePoint(clock.now(), balance))

    def build_transaction_stats(self) -> TransactionStats:
        transactions = self._transactions.values()
        counts = Counter(tx.status for tx in transactions)
        suspicious = self._bank.audit_log.suspicious_transactions()
        return TransactionStats(
            total=len(transactions),
            attempts=sum(tx.attempts for tx in transactions),
            completed=counts[TransactionStatus.COMPLETED],
            failed=counts[TransactionStatus.FAILED],
            suspicious=sum(
                entry.transaction_id in self._transactions for entry in suspicious
            ),
        )

    def build_bank_report(self) -> BankReport:
        return BankReport(
            client_count=self._bank.client_count,
            account_count=self._bank.account_count,
            accounts_by_status=self._accounts_by_status(),
            accounts_by_type=self._accounts_by_type(),
            transactions=self.build_transaction_stats(),
            fees_by_currency=self._fees_by_currency(),
            balances_by_currency=self._balances_by_currency(),
            ranking=tuple(
                ClientBalance(
                    client.full_name,
                    self._bank.get_total_balance(client_id=client.client_id),
                )
                for client in self._bank.get_clients_ranking()
            ),
        )

    def build_client_report(self, client_id: UUID) -> ClientReport:
        client = self._bank._get_client(client_id)
        owned = [
            account
            for account in self._bank.accounts
            if self._bank._account_owners[account.account_number] == client_id
        ]
        accounts = tuple(
            AccountSummary(
                number=account.masked_number,
                account_type=type(account).__name__,
                status=account.status.value,
                balance=account.balance,
                currency=account.currency.value,
            )
            for account in owned
            if account.status is not AccountStatus.CLOSED
        )
        history = self._client_history({account.account_id for account in owned})
        received: defaultdict[str, Decimal] = defaultdict(Decimal)
        debited: defaultdict[str, Decimal] = defaultdict(Decimal)
        fees: defaultdict[str, Decimal] = defaultdict(Decimal)
        risks = {level.value: 0 for level in RiskLevel}
        for operation in history:
            if operation.risk is not None:
                risks[operation.risk.value] += 1
            if operation.status is not TransactionStatus.COMPLETED:
                continue
            if operation.incoming:
                received[operation.currency] += operation.amount
            else:
                debited[operation.currency] += operation.amount + operation.fee
                if operation.fee:
                    fees[operation.currency] += operation.fee

        return ClientReport(
            full_name=client.full_name,
            accounts=accounts,
            history=history,
            received_by_currency=dict(received),
            debited_by_currency=dict(debited),
            fees_by_currency=dict(fees),
            risk_counts=risks,
            balance_history=tuple(self._history.get(client_id, ())),
        )

    def build_risk_report(self) -> RiskReport:
        audit = self._bank.audit_log
        risks = {level.value: 0 for level in RiskLevel}
        factors = {factor.value: 0 for factor in RiskFactor}
        profiles: defaultdict[UUID, Counter[RiskLevel]] = defaultdict(Counter)
        blocked = []
        for entry in audit.latest_entries():
            if entry.transaction_id not in self._transactions:
                continue
            risks[entry.risk.value] += 1
            for factor in entry.factors:
                factors[factor.value] += 1
            if entry.client_id is not None:
                profiles[entry.client_id][entry.risk] += 1
            if (
                entry.risk is RiskLevel.HIGH
                and entry.status is TransactionStatus.FAILED
            ):
                tx = self._transactions[entry.transaction_id]
                blocked.append(
                    BlockedTransfer(
                        number=self.transaction_number(tx),
                        transaction_id=entry.transaction_id,
                        timestamp=entry.timestamp,
                        full_name=tx.sender.owner,
                        amount=entry.amount,
                        currency=entry.currency.value,
                        factors=entry.factors,
                    )
                )

        clients = [
            ClientRisk(
                full_name=self._bank._get_client(client_id).full_name,
                low=counts[RiskLevel.LOW],
                medium=counts[RiskLevel.MEDIUM],
                high=counts[RiskLevel.HIGH],
            )
            for client_id, counts in profiles.items()
        ]
        clients.sort(key=lambda c: (-c.high, -c.medium, c.full_name))
        errors = Counter(
            entry.error
            for entry in audit.filter()
            if entry.transaction_id in self._transactions and entry.error is not None
        )
        return RiskReport(
            risk_counts=risks,
            factor_counts=factors,
            blocked=tuple(blocked),
            clients=tuple(clients),
            error_counts=dict(errors),
        )

    @staticmethod
    def export_to_json(report: Report, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        write_json(path, report_data(report))

    @staticmethod
    def export_to_csv(report: Report, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        write_csv(path, report_data(report))

    @staticmethod
    def save_charts(
        bank: BankReport, client: ClientReport, risks: RiskReport, directory: Path
    ) -> None:
        from .charts import balance_history, client_balances, risk_distribution

        directory.mkdir(parents=True, exist_ok=True)
        risk_distribution(risks).savefig(directory / "risk_distribution.png")
        client_balances(bank).savefig(directory / "client_balances.png")
        balance_history(client).savefig(directory / "balance_history.png")

    def _client_history(self, account_ids: set[UUID]) -> tuple[ClientOperation, ...]:
        history = []
        for entry in self._bank.audit_log.filter():
            tx = self._transactions.get(entry.transaction_id)
            if tx is None or entry.status is TransactionStatus.QUEUED:
                continue
            if entry.sender_id in account_ids:
                history.append(
                    ClientOperation(
                        number=self.transaction_number(tx),
                        transaction_id=entry.transaction_id,
                        timestamp=entry.timestamp,
                        account=tx.sender.masked_number,
                        counterparty=f"{tx.recipient.owner} {tx.recipient.masked_number}",
                        incoming=False,
                        amount=entry.amount,
                        currency=entry.currency.value,
                        status=entry.status,
                        fee=tx.fee,
                        risk=entry.risk,
                        factors=entry.factors,
                    )
                )
            if (
                entry.recipient_id in account_ids
                and entry.status is TransactionStatus.COMPLETED
            ):
                history.append(
                    ClientOperation(
                        number=self.transaction_number(tx),
                        transaction_id=entry.transaction_id,
                        timestamp=entry.timestamp,
                        account=tx.recipient.masked_number,
                        counterparty=f"{tx.sender.owner} {tx.sender.masked_number}",
                        incoming=True,
                        amount=tx.credited_amount,
                        currency=tx.recipient.currency.value,
                        status=entry.status,
                    )
                )
        return tuple(history)

    def _fees_by_currency(self) -> dict[str, Decimal]:
        fees: defaultdict[str, Decimal] = defaultdict(Decimal)
        completed = (
            trx
            for trx in self._transactions.values()
            if trx.status == TransactionStatus.COMPLETED and trx.fee != Decimal(0)
        )
        for trx in completed:
            fees[trx.currency.value] += trx.fee
        return dict(fees)

    def _balances_by_currency(self) -> dict[str, Decimal]:
        balances: dict[str, Decimal] = {}
        for currency in Currency:
            balances[currency.value] = self._bank.get_total_balance(currency)
        return balances

    def _accounts_by_status(self) -> dict[str, int]:
        return {
            status.value: len(self._bank.search_accounts(status))
            for status in AccountStatus
        }

    def _accounts_by_type(self) -> dict[str, int]:
        counts: Counter[str] = Counter()
        for account in self._bank.accounts:
            counts[type(account).__name__] += 1
        return dict(counts)
