from dataclasses import FrozenInstanceError, fields
from datetime import date, datetime
from decimal import Decimal

import pytest

from src import clock
from src.accounts import BankAccount, Currency, InvestmentAccount
from src.bank import Bank, Client
from src.exceptions import ClientError, CurrencyValidationError
from src.reports import BankReport, ReportBuilder, TransactionStats
from src.transactions import Transaction, TransactionStatus, TransactionType
from src.transactions.processor import TransactionProcessor
from src.transactions.queue import TransactionQueue


@pytest.fixture
def client() -> Client:
    return Client(
        "Иванов",
        "Иван",
        date(1990, 1, 1),
        "+79991234567",
        "ivan@example.org",
        password="Test password for reports",
    )


def test_empty_transaction_stats() -> None:
    stats = ReportBuilder(Bank(), []).build_transaction_stats()
    assert stats == TransactionStats(0, 0, 0, 0, 0)
    for field in fields(stats):
        with pytest.raises(FrozenInstanceError):
            setattr(stats, field.name, 1)


def test_client_report_distinguishes_unknown_client_from_empty_history(
    client: Client,
) -> None:
    bank = Bank()
    builder = ReportBuilder(bank, [])
    with pytest.raises(ClientError, match="Client not found"):
        builder.build_client_report(client.client_id)

    with clock.at(datetime(2026, 1, 15, 10)):
        bank.add_client(client)
    report = builder.build_client_report(client.client_id)
    assert report.full_name == client.full_name
    assert report.accounts == report.history == ()
    assert report.received_by_currency == report.debited_by_currency == {}
    assert report.fees_by_currency == {}
    assert report.risk_counts == {"low": 0, "medium": 0, "high": 0}
    assert report.net_change(Currency.USD) == Decimal(0)


@pytest.mark.parametrize("currency", ["USD", None])
def test_net_change_rejects_invalid_currency(client: Client, currency) -> None:
    bank = Bank()
    with clock.at(datetime(2026, 1, 15, 10)):
        bank.add_client(client)
    report = ReportBuilder(bank, []).build_client_report(client.client_id)
    with pytest.raises(CurrencyValidationError):
        report.net_change(currency)


def test_client_report_tracks_both_sides_of_own_transfer_after_retry(
    client: Client,
) -> None:
    start = datetime(2026, 1, 15, 10)
    bank = Bank()
    queue = TransactionQueue()
    processor = TransactionProcessor()
    with clock.at(start):
        bank.add_client(client)
        sender = bank.open_account(
            client.client_id, BankAccount, Currency.USD, Decimal("10.10")
        )
        recipient = bank.open_account(client.client_id, BankAccount, Currency.RUB)
        tx = Transaction(
            sender, recipient, Decimal(10), transaction_type=TransactionType.EXTERNAL
        )
        queue.add(tx)
        queue.add(Transaction(sender, recipient, Decimal(1000)))
        processor.process_ready(queue)
        builder = ReportBuilder(bank, [tx, tx])
        assert builder.build_client_report(client.client_id).history == ()

    with clock.at(start + processor.RETRY_DELAY):
        processor.set_rate(Currency.USD, Currency.RUB, Decimal(90))
        processor.process_ready(queue)
        bank.close_account(sender.account_number)
        bank.freeze_account(recipient.account_number)

    report = builder.build_client_report(client.client_id)
    (account,) = report.accounts
    assert account.number == recipient.masked_number
    assert account.status == "frozen" and account.balance == Decimal(900)
    debit, credit = report.history
    assert not debit.incoming and credit.incoming
    assert debit.account == sender.masked_number
    assert credit.account == recipient.masked_number
    assert debit.timestamp == credit.timestamp == start + processor.RETRY_DELAY
    assert report.debited_by_currency == {"USD": Decimal("10.10")}
    assert report.fees_by_currency == {"USD": Decimal("0.10")}
    assert report.received_by_currency == {"RUB": Decimal(900)}
    assert report.risk_counts == {"low": 0, "medium": 1, "high": 0}
    assert report.net_change(Currency.USD) == Decimal("-10.10")
    assert report.net_change(Currency.RUB) == Decimal(900)
    assert report.net_change(Currency.EUR) == Decimal(0)


def test_client_balance_snapshots_are_independent_of_later_changes(
    client: Client,
) -> None:
    bank = Bank()
    builder = ReportBuilder(bank, [])
    with clock.at(datetime(2026, 1, 15, 10)):
        bank.add_client(client)
        rub = bank.open_account(
            client.client_id, BankAccount, Currency.RUB, Decimal(15)
        )
        bank.open_account(client.client_id, BankAccount, Currency.USD, Decimal(20))
        builder.record_balance(client.client_id)
        earlier = builder.build_client_report(client.client_id)
        bank_report = builder.build_bank_report()
        rub.deposit(Decimal("0.50"))
        builder.record_balance(client.client_id)

    later = builder.build_client_report(client.client_id)
    assert len(earlier.balance_history) == 1
    assert bank_report.ranking[0].balance_rub == Decimal(15)
    assert [point.balance_rub for point in later.balance_history] == [
        Decimal(15),
        Decimal("15.50"),
    ]


def test_bank_report_counts_accounts_by_status_and_type(client: Client) -> None:
    bank = Bank()
    builder = ReportBuilder(bank, [])
    empty = builder.build_bank_report()
    assert empty.accounts_by_status == {"active": 0, "frozen": 0, "closed": 0}
    assert empty.accounts_by_type == {}

    with clock.at(datetime(2026, 1, 15, 10)):
        bank.add_client(client)
        bank.open_account(client.client_id, BankAccount, Currency.RUB)
        bank.open_account(client.client_id, BankAccount, Currency.USD)
        frozen = bank.open_account(client.client_id, BankAccount, Currency.EUR)
        closed = bank.open_account(client.client_id, InvestmentAccount, Currency.RUB)
        bank.freeze_account(frozen.account_number)
        bank.close_account(closed.account_number)

    report = builder.build_bank_report()
    assert report.accounts_by_status == {"active": 2, "frozen": 1, "closed": 1}
    assert sum(report.accounts_by_status.values()) == report.account_count
    assert report.accounts_by_type == {"BankAccount": 3, "InvestmentAccount": 1}
    assert sum(report.accounts_by_type.values()) == report.account_count


def test_bank_report_counts_the_whole_registry(client: Client) -> None:
    bank = Bank()
    with clock.at(datetime(2026, 1, 15, 10)):
        bank.add_client(client)
        sender = bank.open_account(
            client.client_id, BankAccount, Currency.RUB, Decimal(50)
        )
        recipient = bank.open_account(client.client_id, BankAccount, Currency.RUB)
        transfers = [Transaction(sender, recipient, Decimal(n)) for n in (10, 20, 30)]
        queue = TransactionQueue()
        for tx in transfers:
            queue.add(tx)
        TransactionProcessor().process_ready(queue)
        bank.freeze_account(recipient.account_number)

    report = ReportBuilder(bank, transfers).build_bank_report()
    assert isinstance(report, BankReport)
    assert report.client_count == 1
    assert report.account_count == 2
    assert report.fees_by_currency == {}
    assert report.transactions == TransactionStats(
        total=3, attempts=3, completed=2, failed=1, suspicious=1
    )


def test_bank_report_keeps_balances_for_all_currencies(client: Client) -> None:
    bank = Bank()
    builder = ReportBuilder(bank, [])
    empty = builder.build_bank_report()
    with clock.at(datetime(2026, 1, 15, 10)):
        bank.add_client(client)
        bank.open_account(client.client_id, BankAccount, Currency.USD, Decimal("10.50"))
        frozen = bank.open_account(
            client.client_id, BankAccount, Currency.USD, Decimal(2)
        )
        bank.freeze_account(frozen.account_number)
        bank.open_account(client.client_id, BankAccount, Currency.KZT, Decimal(500))

    report = builder.build_bank_report()
    assert empty.balances_by_currency == {
        currency.value: Decimal(0) for currency in Currency
    }
    assert report.balances_by_currency == {
        "USD": Decimal("12.50"),
        "EUR": Decimal(0),
        "RUB": Decimal(0),
        "KZT": Decimal(500),
        "CNY": Decimal(0),
    }
    assert all(
        isinstance(amount, Decimal) for amount in report.balances_by_currency.values()
    )


def test_bank_report_sums_paid_fees_in_sender_currency(client: Client) -> None:
    bank = Bank()
    queue = TransactionQueue()
    processor = TransactionProcessor()
    processor.set_rate(Currency.USD, Currency.RUB, Decimal(90))
    with clock.at(datetime(2026, 1, 15, 10)):
        bank.add_client(client)
        rub = bank.open_account(
            client.client_id, BankAccount, Currency.RUB, Decimal(500)
        )
        usd = bank.open_account(
            client.client_id, BankAccount, Currency.USD, Decimal(50)
        )
        eur = bank.open_account(client.client_id, BankAccount, Currency.EUR)
        recipient = BankAccount("Анна", Currency.RUB)
        external = TransactionType.EXTERNAL
        transfers = [
            Transaction(
                eur,
                BankAccount("Олег", Currency.EUR),
                Decimal(10),
                transaction_type=external,
            ),
            Transaction(rub, recipient, Decimal(250), transaction_type=external),
            Transaction(rub, recipient, Decimal("10.50"), transaction_type=external),
            Transaction(usd, recipient, Decimal(10), transaction_type=external),
        ]
        for tx in transfers:
            queue.add(tx)
        processor.process_ready(queue)

    assert transfers[0].status is TransactionStatus.FAILED
    assert transfers[-1].credited_amount == Decimal(900)
    report = ReportBuilder(bank, transfers).build_bank_report()
    assert report.fees_by_currency == {"RUB": Decimal("2.61"), "USD": Decimal("0.10")}


def test_stats_count_each_selected_transfer_once_and_keep_earlier_results(
    client: Client,
) -> None:
    start = datetime(2026, 1, 15, 10)
    bank = Bank()
    queue = TransactionQueue()
    processor = TransactionProcessor()
    with clock.at(start):
        bank.add_client(client)
        sender = bank.open_account(
            client.client_id, BankAccount, Currency.USD, Decimal(50)
        )
        recipient = BankAccount("Анна", Currency.RUB)
        tx = Transaction(sender, recipient, Decimal(10))
        queue.add(tx)
        queue.add(Transaction(sender, recipient, Decimal(1000)))
        processor.process_ready(queue)
        builder = ReportBuilder(bank, [tx, tx])
        first = builder.build_transaction_stats()
        assert first == TransactionStats(
            total=1, attempts=1, completed=0, failed=0, suspicious=1
        )

    with clock.at(start + processor.RETRY_DELAY):
        processor.set_rate(Currency.USD, Currency.RUB, Decimal(90))
        processor.process_ready(queue)
    assert builder.build_transaction_stats() == TransactionStats(
        total=1, attempts=2, completed=1, failed=0, suspicious=1
    )
    assert first.attempts == 1 and first.completed == 0
    risks = builder.build_risk_report()
    assert risks.risk_counts == {"low": 0, "medium": 1, "high": 0}
    assert risks.factor_counts["new_recipient"] == 1
    assert risks.error_counts == {"Exchange rate unavailable": 1}
    assert risks.clients[0].medium == 1
    assert risks.blocked == ()
    with pytest.raises(ValueError, match="sender accounts"):
        ReportBuilder(Bank(), [tx])


@pytest.mark.parametrize(
    "bank, transactions", [(None, []), (Bank(), None), (Bank(), [1])]
)
def test_invalid_report_inputs(bank, transactions) -> None:
    with pytest.raises(TypeError):
        ReportBuilder(bank, transactions)
