from dataclasses import FrozenInstanceError, asdict, fields
from decimal import Decimal

import pytest

from src.reports import BankReport, TransactionStats


def test_bank_report_contains_immutable_transaction_stats() -> None:
    stats = TransactionStats(
        total=40, attempts=41, completed=36, failed=4, suspicious=28
    )
    report = BankReport(
        client_count=8,
        account_count=12,
        accounts_by_status={"active": 11, "frozen": 1, "closed": 0},
        accounts_by_type={
            "BankAccount": 9,
            "SavingsAccount": 1,
            "PremiumAccount": 1,
            "InvestmentAccount": 1,
        },
        transactions=stats,
        fees_by_currency={"RUB": Decimal("2.50")},
        balances_by_currency={"RUB": Decimal("778397.50")},
        ranking=(),
    )

    assert report.transactions.completed == 36
    assert asdict(report)["transactions"] == asdict(stats)
    for field in fields(report):
        with pytest.raises(FrozenInstanceError):
            setattr(report, field.name, None)
