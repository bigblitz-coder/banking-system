from datetime import datetime
from decimal import Decimal
from pathlib import Path

from src import clock
from src.accounts import Currency
from src.bank import Bank
from src.reports import ReportBuilder
from src.transactions import TransactionStatus
from src.transactions.processor import TransactionProcessor
from src.transactions.queue import TransactionQueue

from .generator import generate_transactions
from .reports import print_event, show_reports
from .setup import create_bank


def run_demo(output_dir: Path | None = None) -> Bank:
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
        builder = ReportBuilder(bank, transactions)
        client_id = clients["ivan"].client_id
        builder.record_balance(client_id)
        for tx in transactions:
            queue.add(tx)
            print_event(builder.transaction_number(tx), tx)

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
                print_event(builder.transaction_number(tx), tx)
            builder.record_balance(client_id)

    print(f"Осталось в очереди: {len(queue)}")
    show_reports(builder, client_id, output_dir)
    return bank
