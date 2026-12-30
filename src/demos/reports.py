from collections import Counter
from uuid import UUID

from src import clock
from src.accounts import BankAccount, Currency
from src.audit import AuditLog, RiskFactor
from src.bank import Bank, Client
from src.transactions import (
    Transaction,
    TransactionPriority,
    TransactionStatus,
    TransactionType,
)

FACTORS = {
    RiskFactor.LARGE_AMOUNT: "крупная сумма",
    RiskFactor.FREQUENT: "частые переводы",
    RiskFactor.NEW_RECIPIENT: "новый получатель",
    RiskFactor.NIGHT: "ночная заявка",
}


def print_event(number: int, tx: Transaction) -> None:
    label = tx.status.name
    details = ""
    if tx.status is TransactionStatus.QUEUED:
        if tx.attempts:
            label = "RETRY"
            details = f" | {tx.failure_reason}, повтор в {tx.scheduled_at:%H:%M:%S}"
        elif tx.scheduled_at > tx.created_at:
            details = f" | на {tx.scheduled_at:%H:%M:%S}"
        elif tx.priority is TransactionPriority.HIGH:
            details = " | высокий приоритет"
        elif tx.transaction_type is TransactionType.EXTERNAL:
            details = " | внешний перевод"
    elif tx.status is TransactionStatus.FAILED:
        details = f" | {tx.failure_reason}"
    else:
        if tx.fee:
            details += f" | комиссия {tx.fee:.2f} {tx.currency.value}"
        if tx.currency is not tx.recipient.currency:
            details += (
                f" | зачислено {tx.credited_amount:.2f} {tx.recipient.currency.value}"
            )
    print(
        f"{clock.now():%H:%M:%S} #{number:02d} [{label}] "
        f"{_account_label(tx.sender)} → {_account_label(tx.recipient)}: "
        f"{tx.amount:.2f} {tx.currency.value}{details}"
    )


def print_client(
    client: Client,
    accounts: dict[str, BankAccount],
    audit: AuditLog,
    by_id: dict[UUID, tuple[int, Transaction]],
) -> None:
    print(f"\n=== Счета клиента: {client.full_name} ===")
    numbers = client.account_numbers
    for account in accounts.values():
        if account.account_number in numbers:
            print(
                f"****{account.account_number[-4:]} {type(account).__name__}: "
                f"{account.balance:.2f} {account.currency.value}"
            )

    print("\nИстория операций:")
    for entry in audit.filter():
        if entry.status is TransactionStatus.QUEUED:
            continue
        number, tx = by_id[entry.transaction_id]
        prefix = f"{entry.timestamp:%H:%M:%S} #{number:02d}"
        if entry.client_id == client.client_id:
            debit = f"-{tx.amount + tx.fee:.2f}"
            if entry.status is TransactionStatus.FAILED:
                debit = f"Отклонено: {tx.amount:.2f}"
            print(
                f"{prefix} ****{tx.sender.account_number[-4:]} {debit} {tx.currency.value}"
                f" → {_account_label(tx.recipient)}"
            )
        if (
            tx.recipient.account_number in numbers
            and entry.status is TransactionStatus.COMPLETED
        ):
            print(
                f"{prefix} ****{tx.recipient.account_number[-4:]} "
                f"+{tx.credited_amount:.2f} {tx.recipient.currency.value} ← {_account_label(tx.sender)}"
            )

    print("\nПодозрительные переводы клиента:")
    for entry in audit.suspicious_transactions():
        if entry.client_id == client.client_id:
            number, tx = by_id[entry.transaction_id]
            reasons = ", ".join(FACTORS[factor] for factor in entry.factors)
            print(
                f"#{number:02d} {tx.amount:.2f} {tx.currency.value} → {_account_label(tx.recipient)} | "
                f"{entry.risk.name}: {reasons} | {entry.status.name}"
            )


def print_summary(bank: Bank, transactions: list[Transaction]) -> None:
    counts = Counter(tx.status for tx in transactions)
    print("\n=== Статистика переводов ===")
    print(f"Всего переводов: {len(transactions)}")
    print(f"Попыток исполнения: {len(bank.audit_log.filter())}")
    print(f"Выполнено: {counts[TransactionStatus.COMPLETED]}")
    print(f"Отклонено: {counts[TransactionStatus.FAILED]}")
    print(f"Подозрительных: {len(bank.audit_log.suspicious_transactions())}")

    print("\nТоп-3 клиентов по балансу в RUB:")
    for rank, client in enumerate(bank.get_clients_ranking()[:3], start=1):
        balance = bank.get_total_balance(client_id=client.client_id)
        print(f"{rank}. {client.full_name}: {balance:.2f} RUB")

    print("\nОбщий баланс банка:")
    for currency in (Currency.RUB, Currency.USD, Currency.EUR):
        print(f"{bank.get_total_balance(currency):.2f} {currency.value}")


def _account_label(account: BankAccount) -> str:
    return f"{account.owner} ****{account.account_number[-4:]}"
