import pytest

from src.main import demo_withdrawals, main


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
