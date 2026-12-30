from decimal import Decimal

from src.accounts import (
    AccountStatus,
    BankAccount,
    Currency,
    PremiumAccount,
    SavingsAccount,
)
from src.transactions import Transaction, TransactionPriority, TransactionType
from src.transactions.processor import TransactionProcessor
from src.transactions.queue import TransactionQueue


def demo_transactions() -> None:
    print("\n=== Transaction queue ===")
    ivan = BankAccount("Иван", Currency.RUB, Decimal(1000))
    anna = BankAccount("Анна", Currency.RUB, Decimal(100))
    usd = BankAccount("Мария", Currency.USD, Decimal(10))
    external = BankAccount("Олег", Currency.RUB)
    frozen = BankAccount("Ирина", Currency.RUB, Decimal(100), AccountStatus.FROZEN)
    premium = PremiumAccount(
        "Павел", Currency.RUB, overdraft_limit=Decimal(300), withdrawal_fee=Decimal(25)
    )
    savings = SavingsAccount(
        "Ольга",
        Currency.RUB,
        Decimal(600),
        min_balance=Decimal(500),
        monthly_rate=Decimal("0.01"),
    )
    queue = TransactionQueue()
    for transaction in (
        Transaction(ivan, anna, Decimal(100)),
        Transaction(
            ivan, external, Decimal(200), transaction_type=TransactionType.EXTERNAL
        ),
        Transaction(premium, anna, Decimal(100)),
        Transaction(premium, ivan, Decimal(50)),
        Transaction(savings, anna, Decimal(100)),
        Transaction(savings, anna, Decimal(1)),
        Transaction(ivan, frozen, Decimal(10)),
        Transaction(frozen, ivan, Decimal(10)),
        Transaction(anna, ivan, Decimal(50)),
        Transaction(usd, anna, Decimal(10), priority=TransactionPriority.HIGH),
    ):
        queue.add(transaction)

    processor = TransactionProcessor()
    processor.set_rate(Currency.USD, Currency.RUB, Decimal(90))
    print(f"Queued: {len(queue)}")
    for index, transaction in enumerate(processor.process_ready(queue), start=1):
        reason = f": {transaction.failure_reason}" if transaction.failure_reason else ""
        print(
            f"{index}. {transaction.sender.owner} -> {transaction.recipient.owner}: "
            f"{transaction.amount:.2f} {transaction.currency.value}, "
            f"fee: {transaction.fee:.2f}, {transaction.status.value}{reason}"
        )
        if (
            transaction.currency is not transaction.recipient.currency
            and transaction.credited_amount
        ):
            print(
                f"   Credited: {transaction.credited_amount:.2f} {transaction.recipient.currency.value}"
            )
    print(f"Remaining in queue: {len(queue)}")
