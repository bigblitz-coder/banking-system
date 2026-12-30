import csv
import json
from contextlib import redirect_stdout
from dataclasses import replace
from datetime import date, datetime
from decimal import Decimal
from io import StringIO
from pathlib import Path

import pytest
from matplotlib.image import imread

from src import clock
from src.bank import Bank, Client
from src.demos.runner import run_demo
from src.reports import ReportBuilder


@pytest.fixture(scope="module")
def output(tmp_path_factory: pytest.TempPathFactory) -> Path:
    directory = tmp_path_factory.mktemp("demo") / "output"
    with redirect_stdout(StringIO()):
        bank = run_demo(directory)
    text = "\n".join(
        file.read_text(encoding="utf-8") for file in (directory / "reports").iterdir()
    )
    for client in bank.get_clients_ranking():
        assert client.email not in text and client.phone not in text
        assert all(number not in text for number in client.account_numbers)
    return directory


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file))


def test_client_exports_keep_money_and_converted_credit_exact(output: Path) -> None:
    reports = output / "reports"
    data = json.loads((reports / "client.json").read_text(encoding="utf-8"))
    assert data["net_by_currency"] == {"RUB": "-4422.50"}
    assert data["fees_by_currency"] == {"RUB": "2.50"}
    assert data["accounts"] == read_csv(reports / "client_accounts.csv")
    assert [Decimal(row["balance"]) for row in data["accounts"]] == [
        Decimal("48804.50"),
        Decimal("116773.00"),
    ]
    history = read_csv(reports / "client_history.csv")
    assert len(history) == len(data["history"]) == 17
    (credit,) = [row for row in history if row["number"] == "9"]
    assert credit["amount"] == "1500.00" and credit["currency"] == "RUB"
    assert credit["timestamp"] == "2026-01-15T10:00:30"
    assert credit["account"] == "****1001"
    totals = read_csv(reports / "client.csv")
    assert {
        "section": "net_by_currency",
        "metric": "RUB",
        "value": "-4422.50",
    } in totals
    assert "Изменение баланса: -4422.50 RUB" in (reports / "client.txt").read_text(
        encoding="utf-8"
    )


def test_balance_history_includes_initial_state_and_every_batch(output: Path) -> None:
    reports = output / "reports"
    points = read_csv(reports / "client_balance_history.csv")
    data = json.loads((reports / "client.json").read_text(encoding="utf-8"))
    assert points == data["balance_history"]
    assert len(points) == 13
    assert points[0]["timestamp"] == points[1]["timestamp"] == "2026-01-15T10:00:00"
    assert points[2]["timestamp"] == "2026-01-15T10:00:30"
    assert points[-1]["timestamp"] == "2026-01-15T10:10:00"
    amounts = [Decimal(point["balance_rub"]) for point in points]
    assert amounts[0] == 170_000 and amounts[-1] == Decimal("165577.50")
    assert amounts[2] - amounts[1] == 1500
    assert amounts[-1] - amounts[0] == Decimal(data["net_by_currency"]["RUB"])


def test_bank_exports_include_full_ranking(output: Path) -> None:
    reports = output / "reports"
    bank = json.loads((reports / "bank.json").read_text(encoding="utf-8"))
    ranking = read_csv(reports / "bank_ranking.csv")
    assert ranking == bank["ranking"]
    assert len(ranking) == bank["client_count"] == 8
    assert ranking[0]["full_name"] == "Петрова Анна"
    balances = [Decimal(row["balance_rub"]) for row in ranking]
    assert balances == sorted(balances, reverse=True)
    assert sum(balances) == Decimal(bank["balances_by_currency"]["RUB"])
    assert {"section": "transactions", "metric": "attempts", "value": "41"} in read_csv(
        reports / "bank.csv"
    )
    assert "778397.50 RUB" in (reports / "bank.txt").read_text(encoding="utf-8")


def test_risk_exports_separate_transfers_from_attempt_errors(output: Path) -> None:
    reports = output / "reports"
    risks = json.loads((reports / "risks.json").read_text(encoding="utf-8"))
    assert risks["risk_counts"] == {"low": 12, "medium": 26, "high": 2}
    assert risks["factor_counts"] == {
        "new_recipient": 26,
        "frequent": 1,
        "large_amount": 1,
        "night": 0,
    }
    assert sum(risks["error_counts"].values()) == 5
    assert risks["error_counts"]["Exchange rate unavailable"] == 1
    assert risks["blocked_count"] == 2
    assert [row["number"] for row in read_csv(reports / "risks_blocked.csv")] == [
        "2",
        "5",
    ]
    assert {"section": "risk_counts", "metric": "high", "value": "2"} in read_csv(
        reports / "risks.csv"
    )
    clients = read_csv(reports / "risks_clients.csv")
    assert clients[0] == {
        "full_name": "Иванов Иван",
        "low": "4",
        "medium": "5",
        "high": "2",
    }
    for level, count in risks["risk_counts"].items():
        assert sum(int(row[level]) for row in clients) == count
    assert "Заблокировано из-за высокого риска: 2" in (reports / "risks.txt").read_text(
        encoding="utf-8"
    )


@pytest.mark.parametrize(
    "name", ["risk_distribution", "client_balances", "balance_history"]
)
def test_saved_chart_is_a_nonempty_png(output: Path, name: str) -> None:
    image = imread(output / "charts" / f"{name}.png")
    assert image.shape[0] >= 400 and image.shape[1] >= 600
    assert image[:, :, :3].min() < 0.5


def test_empty_reports_and_csv_escaping(tmp_path: Path) -> None:
    client = Client(
        "Петров",
        "Иван",
        date(1990, 1, 1),
        "+79991234567",
        "ivan@example.org",
        password="Test password for reports",
    )
    bank = Bank()
    builder = ReportBuilder(bank, [])
    empty = builder.build_bank_report()
    with clock.at(datetime(2026, 1, 15, 10)):
        bank.add_client(client)
    report = builder.build_client_report(client.client_id)
    risks = builder.build_risk_report()
    assert not any(risks.risk_counts.values())
    assert risks.error_counts == {}
    builder.save_charts(empty, report, risks, tmp_path / "charts")
    assert len(list((tmp_path / "charts").glob("*.png"))) == 3

    path = tmp_path / "reports" / "client.csv"
    name = '=Тест, "Иван"'
    builder.export_to_csv(replace(report, full_name=name), path)
    assert read_csv(path)[0]["value"] == "'" + name
    assert read_csv(path.with_name("client_history.csv")) == []
    builder.export_to_csv(report, path)
    assert read_csv(path)[0]["value"] == client.full_name
