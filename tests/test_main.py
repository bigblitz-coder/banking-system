import re
from contextlib import redirect_stdout
from datetime import datetime, timedelta
from decimal import Decimal
from io import StringIO
from random import Random
from unittest.mock import patch

import pytest

from src import clock
from src.accounts import (
    AccountStatus,
    BankAccount,
    Currency,
    InvestmentAccount,
    PremiumAccount,
    SavingsAccount,
)
from src.audit import RiskFactor, RiskLevel
from src.bank import Bank
from src.demos.generator import choose_accounts
from src.demos.runner import run_demo
from src.exceptions import InvalidOperationError
from src.transactions import TransactionStatus


@pytest.fixture(scope="module")
def demo() -> tuple[Bank, str]:
    output = StringIO()
    night = datetime(2026, 1, 1, 2)
    with (
        clock.at(night),
        redirect_stdout(output),
        patch("src.demos.setup.token_urlsafe", return_value="Demo test password"),
    ):
        bank = run_demo()
        assert clock.now() == night
        with pytest.raises(InvalidOperationError, match="Service is unavailable"):
            bank.freeze_account(bank.get_clients_ranking()[0].account_numbers[0])
    return bank, output.getvalue()


def test_bank_and_masked_accounts(demo) -> None:
    bank, output = demo
    clients = bank.get_clients_ranking()
    accounts = bank.search_accounts(AccountStatus.ACTIVE)
    frozen = bank.search_accounts(AccountStatus.FROZEN)
    assert len(clients) == 8 and len(accounts) == 11 and len(frozen) == 1
    assert {type(account) for account in accounts} == {
        BankAccount,
        SavingsAccount,
        PremiumAccount,
        InvestmentAccount,
    }
    assert "Клиентов: 8 | Счетов: 12" in output
    assert "Активных: 11\nЗамороженных: 1\nЗакрытых: 0" in output
    types = output.split("=== Счета по типам ===\n")[1].split("\n\n")[0]
    assert sorted(types.splitlines()) == [
        "BankAccount: 9",
        "InvestmentAccount: 1",
        "PremiumAccount: 1",
        "SavingsAccount: 1",
    ]
    assert "Demo test password" not in output
    for client in clients:
        assert client.email not in output and client.phone not in output
        assert all(number not in output for number in client.account_numbers)


def test_queue_and_execution(demo) -> None:
    bank, output = demo
    queued = re.findall(r"#(\d+) \[QUEUED\]", output)
    finished = re.findall(r"#(\d+) \[(?:COMPLETED|FAILED)\]", output)
    assert queued == [f"{number:02d}" for number in range(1, 41)]
    assert finished[0] == "10" and sorted(finished) == queued
    assert "Осталось в очереди: 0" in output
    entries = bank.audit_log.filter()
    assert len({entry.transaction_id for entry in entries}) == 40
    assert entries[-1].timestamp - entries[0].timestamp == timedelta(minutes=10)


def test_retry_and_conversion(demo) -> None:
    bank, output = demo
    first, second = [
        entry for entry in bank.audit_log.filter() if entry.currency is Currency.EUR
    ]
    assert first.transaction_id == second.transaction_id
    assert first.status is TransactionStatus.QUEUED
    assert first.error == "Exchange rate unavailable"
    assert second.status is TransactionStatus.COMPLETED and second.attempt == 2
    assert second.timestamp - first.timestamp == timedelta(seconds=30)
    assert "10:00:00 #09 [RETRY]" in output
    assert "10:00:30 #09 [COMPLETED]" in output
    assert "зачислено 1500.00 RUB" in output


def test_rejections_and_suspicious_transfers(demo) -> None:
    bank, output = demo
    audit = bank.audit_log
    blocked = audit.filter(risk=RiskLevel.HIGH)
    assert [entry.factors for entry in blocked] == [
        (RiskFactor.LARGE_AMOUNT,),
        (RiskFactor.FREQUENT,),
    ]
    assert all(entry.status is TransactionStatus.FAILED for entry in blocked)
    assert audit.error_statistics() == {
        "Transaction blocked due to high risk": 2,
        "Insufficient funds for transfer": 1,
        "Account is frozen": 1,
        "Exchange rate unavailable": 1,
    }
    suspicious = output.split("Подозрительные переводы клиента:\n")[1].split("\n\n")[0]
    assert "MEDIUM: новый получатель | COMPLETED" in suspicious
    assert "HIGH: крупная сумма | FAILED" in suspicious
    assert "HIGH: частые переводы | FAILED" in suspicious
    assert "#06 " not in suspicious and "#07 " not in suspicious


def test_client_history_shows_actual_money_movements(demo) -> None:
    _, output = demo
    assert "Счета клиента: Иванов Иван" in output
    assert "****1001 BankAccount:" in output and "****1009 SavingsAccount:" in output
    history = output.split("История операций:\n")[1].split("\n\n")[0]
    assert "#03 ****1001 -252.50 RUB → Петрова Анна" in history
    assert "#04 ****1009 -1500.00 RUB → Смирнов Олег" in history
    assert "#02 ****1009 Отклонено: 100000.00 RUB" in history
    assert "#10 ****1001 +900.00 RUB ← Соколова Мария" in history
    assert "#09 ****1001 +1500.00 RUB ← Орлов Максим" in history
    assert history.count("#09 ") == 1 and "#06 " not in history
    assert "Поступило: 4585.00 RUB" in output
    assert "Списано с учётом комиссий: 9007.50 RUB" in output
    assert "Из них комиссии: 2.50 RUB" in output
    assert "Изменение баланса: -4422.50 RUB" in output
    assert "Исходящие переводы: средний риск — 5, высокий — 2" in output


def test_statistics_count_transfers_separately_from_attempts(demo) -> None:
    bank, output = demo
    audit = bank.audit_log
    assert len(audit.filter()) == 41
    assert len(audit.filter(status=TransactionStatus.COMPLETED)) == 36
    assert len(audit.filter(status=TransactionStatus.FAILED)) == 4
    assert (
        "Всего переводов: 40\nПопыток исполнения: 41\nВыполнено: 36\nОтклонено: 4"
        in output
    )
    assert f"Подозрительных: {len(audit.suspicious_transactions())}" in output
    assert "Комиссии за переводы:\n2.50 RUB\n\n" in output


def test_ranking_and_currency_balances(demo) -> None:
    bank, output = demo
    ranking = output.split("Топ-3 клиентов по балансу в RUB:\n")[1].split("\n\n")[0]
    clients = bank.get_clients_ranking()
    assert len(ranking.splitlines()) == 3
    for rank, client in enumerate(clients[:3], start=1):
        balance = bank.get_total_balance(client_id=client.client_id)
        assert f"{rank}. {client.full_name}: {balance:.2f} RUB" in ranking
    assert bank.get_total_balance() == Decimal(776_000) + 900 + 1500 - Decimal("2.50")
    assert bank.get_total_balance(Currency.USD) == 1990
    assert bank.get_total_balance(Currency.EUR) == 1485
    balances = output.split("Общий баланс банка:\n")[1].splitlines()
    assert balances == [
        "1990.00 USD",
        "1485.00 EUR",
        "778397.50 RUB",
        "0.00 KZT",
        "0.00 CNY",
    ]


def test_choose_two_distinct_accounts() -> None:
    accounts = [BankAccount(name, Currency.RUB) for name in ("Иван", "Анна", "Олег")]
    original = accounts.copy()
    rng = Random(42)
    for _ in range(10):
        pair = choose_accounts(accounts, rng)
        assert accounts == original
        assert isinstance(pair, tuple)
        sender, recipient = pair
        assert sender in accounts and recipient in accounts and sender is not recipient
