import csv
from dataclasses import asdict, fields
from datetime import datetime
from enum import Enum
from pathlib import Path

from src.serialization import serialize

from .models import (
    AccountSummary,
    BalancePoint,
    BlockedTransfer,
    ClientBalance,
    ClientOperation,
    ClientReport,
    ClientRisk,
    Report,
    RiskReport,
)

TABLES = {
    "accounts": AccountSummary,
    "history": ClientOperation,
    "balance_history": BalancePoint,
    "ranking": ClientBalance,
    "blocked": BlockedTransfer,
    "clients": ClientRisk,
}


def report_data(report: Report) -> dict[str, object]:
    data = asdict(report)
    if isinstance(report, ClientReport):
        data["net_by_currency"] = report.net_by_currency
    if isinstance(report, RiskReport):
        data["blocked_count"] = len(report.blocked)
    return data


def write_csv(path: Path, data: dict[str, object]) -> None:
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(("section", "metric", "value"))
        for section, value in data.items():
            if isinstance(value, tuple):
                table = path.with_name(f"{path.stem}_{section}.csv")
                _write_table(table, section, value)
            elif isinstance(value, dict):
                for key, amount in value.items():
                    writer.writerow((section, _cell(key), _cell(amount)))
            else:
                writer.writerow(("summary", section, _cell(value)))


def _write_table(path: Path, section: str, rows: tuple[dict[str, object], ...]) -> None:
    columns = [field.name for field in fields(TABLES[section])]
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(columns)
        for row in rows:
            writer.writerow(_cell(row[key]) for key in columns)


def _cell(value: object) -> object:
    if isinstance(value, tuple):
        return "|".join(serialize(item) for item in value)
    if isinstance(value, (datetime, Enum)):
        return serialize(value)
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value
