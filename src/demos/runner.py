from datetime import datetime
from decimal import Decimal

from src import clock
from src.accounts import Currency
from src.bank import Bank
from src.transactions import TransactionStatus
from src.transactions.processor import TransactionProcessor
from src.transactions.queue import TransactionQueue

from .generator import generate_transactions
from .reports import print_client, print_event, print_summary
from .setup import create_bank


def run_demo() -> Bank:
    start = datetime(2026, 1, 15, 10)
    queue = TransactionQueue()
    processor = TransactionProcessor()
    processor.set_rate(Currency.USD, Currency.RUB, Decimal(90))

    with clock.at(start):
        bank, clients, accounts = create_bank()
        print(f"=== Банковский день · {start:%d.%m.%Y} ===")
        print(f"Клиентов: {len(clients)} | Счетов: {len(accounts)}")
        print("\n=== Очередь переводов ===")
        transactions = generate_transactions(accounts)
        by_id = {}
        for number, tx in enumerate(transactions, start=1):
            queue.add(tx)
            by_id[tx.transaction_id] = (number, tx)
            print_event(number, tx)

    print("\n=== Исполнение переводов ===")
    while queue:
        moment = min(
            tx.scheduled_at
            for tx in transactions
            if tx.status is TransactionStatus.QUEUED
        )
        with clock.at(moment):
            if moment == start + processor.RETRY_DELAY:
                processor.set_rate(Currency.EUR, Currency.RUB, Decimal(100))
                print(f"{moment:%H:%M:%S} Курс обновлён: 1 EUR = 100 RUB")
            for tx in processor.process_ready(queue):
                number, _ = by_id[tx.transaction_id]
                print_event(number, tx)

    print(f"Осталось в очереди: {len(queue)}")
    print_client(clients["ivan"], accounts, bank.audit_log, by_id)
    print_summary(bank, transactions)
    return bank
