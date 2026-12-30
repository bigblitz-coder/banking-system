from datetime import datetime
from unittest.mock import patch

import pytest

from src.demos.accounts import demo_withdrawals
from src.demos.bank import demo_bank
from src.demos.transactions import demo_transactions
from src.main import main


def test_demo_continues_after_rejected_operations(
    capsys: pytest.CaptureFixture[str],
) -> None:
    main()
    output = capsys.readouterr().out

    assert "Balance: 1500.00 RUB" in output
    assert "Withdraw: 200.00 RUB, fee: 20.00 RUB" in output
    assert "Deposit failed: Account is frozen" in output
    assert "Withdraw failed: Account is frozen" in output
    assert "Balance: 1000.00 RUB" in output
    assert "Withdraw failed: Insufficient funds\nBalance: 1280.00 RUB" in output
    assert "Balance: 10200.00 | Currency: RUB" in output
    assert "Balance: -225.00 RUB" in output
    assert "After depositing 225 RUB:\nBalance: 0.00 RUB" in output
    assert "Portfolio value: 60000.00 | Total assets: 100000.00" in output
    assert "Projected yearly growth: 4500.00 RUB" in output


def test_same_withdrawal_uses_each_account_rules(
    capsys: pytest.CaptureFixture[str],
) -> None:
    demo_withdrawals()
    lines = capsys.readouterr().out.splitlines()
    accounts = [line for line in lines if line.startswith("Account type:")]
    assert len(accounts) == 4
    for kind, balance in [
        ("Bank", "10.00"),
        ("Savings", "100.00"),
        ("Premium", "-50.00"),
        ("Investment", "700.00"),
    ]:
        assert any(
            f"{kind} Account" in line and f"Balance: {balance} |" in line
            for line in accounts
        )
    assert "Withdraw failed: Insufficient uninvested funds" in lines


def test_bank_demo(
    capsys: pytest.CaptureFixture[str], caplog: pytest.LogCaptureFixture
) -> None:
    passwords = ("Example password for Ivan", "Example password for Anna")
    with (
        patch("src.bank.service.datetime") as clock,
        patch("src.demos.bank.token_urlsafe", side_effect=passwords),
    ):
        clock.now.return_value = datetime(2026, 1, 1, 12)
        demo_bank()
    output = capsys.readouterr().out
    assert "Иванов Иван: login successful" in output
    assert "Frozen accounts: 1" in output
    assert "Иванов Иван: frozen, available: 0.00 RUB" in output
    assert "Иванов Иван: active, available: 1200.00 RUB" in output
    assert "Bank total before closing: 2500.00 RUB" in output
    assert "Savings payout: 500.00 RUB" in output
    assert (
        "Ranking by RUB balance:\nИванов Иван: 1200.00 RUB\nПетрова Анна: 800.00 RUB"
        in output
    )
    assert "Bank total after closing: 2000.00 RUB" in output
    for attempt in (1, 2, 3):
        assert f"Петрова Анна: login attempt {attempt} failed" in output
    assert "Петрова Анна: blocked" in output
    assert "blocked after 3 failed login attempts" in caplog.text
    for password in (*passwords, "wrong password"):
        assert password not in output and password not in caplog.text


def test_bank_demo_at_night(capsys: pytest.CaptureFixture[str]) -> None:
    with patch("src.bank.service.datetime") as clock:
        clock.now.return_value = datetime(2026, 1, 1, 0)
        main()
    output = capsys.readouterr().out
    assert (
        "Bank operation rejected: Service is unavailable from 00:00 to 05:00" in output
    )
    assert "Savings payout:" not in output
    assert "=== Transaction queue ===" not in output


def test_ten_transactions_demo(capsys: pytest.CaptureFixture[str]) -> None:
    with patch("src.bank.service.datetime") as clock:
        clock.now.return_value = datetime(2026, 1, 1, 12)
        demo_transactions()
    output = capsys.readouterr().out
    assert "Queued: 10" in output
    assert output.count(", completed") == 7
    assert (
        "1. Мария -> Анна: 10.00 USD, fee: 0.00, completed\n   Credited: 900.00 RUB"
        in output
    )
    assert "Иван -> Олег: 200.00 RUB, fee: 2.00, completed" in output
    assert output.count("failed: Account is frozen") == 2
    assert output.count("failed: Insufficient funds for transfer") == 1
    assert "Remaining in queue: 0" in output
