from pathlib import Path
from uuid import UUID

from src import clock
from src.accounts import BankAccount
from src.reports import ReportBuilder
from src.reports.text import render_bank, render_client, render_risks
from src.transactions import (
    Transaction,
    TransactionPriority,
    TransactionStatus,
    TransactionType,
)


def print_event(number: int, tx: Transaction) -> None:
    label = tx.status.name
    details = ""
    if tx.status is TransactionStatus.QUEUED:
        if tx.attempts:
            label = "RETRY"
            details = f" | {tx.failure_reason}, повтор в {tx.scheduled_at:%H:%M:%S}"
        elif tx.scheduled_at > tx.created_at:
            details = f" | на {tx.scheduled_at:%H:%M:%S}"
        elif tx.priority is TransactionPriority.HIGH:
            details = " | высокий приоритет"
        elif tx.transaction_type is TransactionType.EXTERNAL:
            details = " | внешний перевод"
    elif tx.status is TransactionStatus.FAILED:
        details = f" | {tx.failure_reason}"
    else:
        if tx.fee:
            details += f" | комиссия {tx.fee:.2f} {tx.currency.value}"
        if tx.currency is not tx.recipient.currency:
            details += (
                f" | зачислено {tx.credited_amount:.2f} {tx.recipient.currency.value}"
            )
    print(
        f"{clock.now():%H:%M:%S} #{number:02d} [{label}] "
        f"{_account_label(tx.sender)} → {_account_label(tx.recipient)}: "
        f"{tx.amount:.2f} {tx.currency.value}{details}"
    )


def show_reports(
    builder: ReportBuilder, client_id: UUID, output_dir: Path | None
) -> None:
    client = builder.build_client_report(client_id)
    risks = builder.build_risk_report()
    bank = builder.build_bank_report()
    for name, report, text in (
        ("client", client, render_client(client)),
        ("risks", risks, render_risks(risks)),
        ("bank", bank, render_bank(bank)),
    ):
        print(f"\n{text}")
        if output_dir is not None:
            path = output_dir / "reports" / name
            builder.export_to_json(report, path.with_suffix(".json"))
            builder.export_to_csv(report, path.with_suffix(".csv"))
            path.with_suffix(".txt").write_text(text + "\n", encoding="utf-8")

    if output_dir is not None:
        builder.save_charts(bank, client, risks, output_dir / "charts")
        print(f"\nОтчёты: {output_dir / 'reports'}")
        print(f"Графики: {output_dir / 'charts'}")


def _account_label(account: BankAccount) -> str:
    return f"{account.owner} {account.masked_number}"
