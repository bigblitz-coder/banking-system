import pytest

from src.main import main


def test_demo_continues_after_rejected_operations(
    capsys: pytest.CaptureFixture[str],
) -> None:
    main()
    output = capsys.readouterr().out

    assert "Balance: 1500.00 RUB" in output
    assert "Deposit failed: Account is frozen" in output
    assert "Withdraw failed: Account is frozen" in output
    assert "Balance: 1000.00 RUB" in output
    assert "Withdraw failed: Insufficient funds" in output
    assert output.splitlines()[-1] == "Balance: 1300.00 RUB"
