from datetime import timedelta
from decimal import Decimal
from random import Random

from src import clock
from src.accounts import AccountStatus, BankAccount, Currency
from src.transactions import Transaction, TransactionPriority, TransactionType


def choose_accounts(
    accounts: list[BankAccount], rng: Random
) -> tuple[BankAccount, BankAccount]:
    sender, receiver = rng.sample(accounts, 2)
    return sender, receiver


def generate_transactions(accounts: dict[str, BankAccount]) -> list[Transaction]:
    ivan = accounts["ivan"]
    anna = accounts["anna"]
    oleg = accounts["oleg"]
    savings = accounts["savings"]
    transactions = [
        Transaction(ivan, anna, Decimal(5000)),
        Transaction(savings, anna, Decimal(100_000)),
        Transaction(
            ivan, anna, Decimal(250), transaction_type=TransactionType.EXTERNAL
        ),
        Transaction(savings, oleg, Decimal(1500)),
        Transaction(ivan, anna, Decimal(100)),
        Transaction(oleg, ivan, Decimal(50_000)),
        Transaction(anna, accounts["irina"], Decimal(100)),
        Transaction(accounts["premium"], ivan, Decimal(1000)),
        Transaction(accounts["eur"], ivan, Decimal(15)),
        Transaction(
            accounts["usd"], ivan, Decimal(10), priority=TransactionPriority.HIGH
        ),
    ]

    active = [
        account
        for account in accounts.values()
        if account.currency is Currency.RUB and account.status is AccountStatus.ACTIVE
    ]
    rng = Random(42)
    start = clock.now()
    for i in range(30):
        sender, recipient = choose_accounts(active, rng)
        amount = Decimal(rng.randint(100, 800))
        scheduled_at = start + timedelta(minutes=1 + i // 3)
        transactions.append(
            Transaction(sender, recipient, amount, scheduled_at=scheduled_at)
        )
    return transactions
