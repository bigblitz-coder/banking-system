from decimal import Decimal

from src.audit import RiskFactor, RiskLevel
from src.transactions import TransactionStatus

from .models import BankReport, ClientReport, RiskReport

FACTORS = {
    RiskFactor.LARGE_AMOUNT: "крупная сумма",
    RiskFactor.FREQUENT: "частые переводы",
    RiskFactor.NEW_RECIPIENT: "новый получатель",
    RiskFactor.NIGHT: "ночная заявка",
}


def render_client(report: ClientReport) -> str:
    lines = [f"=== Счета клиента: {report.full_name} ==="]
    for account in report.accounts:
        status = " (заморожен)" if account.status == "frozen" else ""
        lines.append(
            f"{account.number} {account.account_type}: "
            f"{account.balance:.2f} {account.currency}{status}"
        )
    if not report.accounts:
        lines.append("Нет открытых счетов")

    lines.append("\nИстория операций:")
    if not report.history:
        lines.append("Нет операций")
    for op in report.history:
        if op.incoming:
            amount = f"+{op.amount:.2f}"
        elif op.status is TransactionStatus.FAILED:
            amount = f"Отклонено: {op.amount:.2f}"
        else:
            amount = f"-{op.amount + op.fee:.2f}"
        arrow = "←" if op.incoming else "→"
        lines.append(
            f"{op.timestamp:%H:%M:%S} #{op.number:02d} {op.account} "
            f"{amount} {op.currency} {arrow} {op.counterparty}"
        )

    lines.extend(
        [
            "\nИтоги по переводам клиента:",
            f"Поступило: {_amounts(report.received_by_currency)}",
            f"Списано с учётом комиссий: {_amounts(report.debited_by_currency)}",
            f"Из них комиссии: {_amounts(report.fees_by_currency)}",
            f"Изменение баланса: {_amounts(report.net_by_currency)}",
            (
                f"Исходящие переводы: средний риск — {report.risk_counts['medium']}, "
                f"высокий — {report.risk_counts['high']}"
            ),
            "\nПодозрительные переводы клиента:",
        ]
    )
    suspicious = [
        f"#{op.number:02d} {op.amount:.2f} {op.currency} → {op.counterparty} | "
        f"{op.risk.name}: {_reasons(op.factors)} | {op.status.name}"
        for op in report.history
        if op.risk is not None and op.risk is not RiskLevel.LOW
    ]
    lines.extend(suspicious or ["Нет подозрительных переводов"])
    return "\n".join(lines)


def render_bank(report: BankReport) -> str:
    counts = report.accounts_by_status
    stats = report.transactions
    lines = [
        "=== Отчёт по банку ===",
        f"Клиентов: {report.client_count} | Счетов: {report.account_count}",
        "\n=== Счета по статусам ===",
        f"Активных: {counts['active']}",
        f"Замороженных: {counts['frozen']}",
        f"Закрытых: {counts['closed']}",
        "\n=== Счета по типам ===",
    ]
    lines.extend(f"{kind}: {count}" for kind, count in report.accounts_by_type.items())
    lines.extend(
        [
            "\n=== Статистика переводов ===",
            f"Всего переводов: {stats.total}",
            f"Попыток исполнения: {stats.attempts}",
            f"Выполнено: {stats.completed}",
            f"Отклонено: {stats.failed}",
            f"Подозрительных: {stats.suspicious}",
            "\nКомиссии за переводы:",
            _amounts(report.fees_by_currency)
            if report.fees_by_currency
            else "Комиссий нет",
            "\nТоп-3 клиентов по балансу в RUB:",
        ]
    )
    for rank, client in enumerate(report.ranking[:3], start=1):
        lines.append(f"{rank}. {client.full_name}: {client.balance_rub:.2f} RUB")
    lines.append("\nОбщий баланс банка:")
    for code, balance in report.balances_by_currency.items():
        lines.append(f"{balance:.2f} {code}")
    return "\n".join(lines)


def render_risks(report: RiskReport) -> str:
    counts = report.risk_counts
    lines = [
        "=== Риски переводов ===",
        f"Низкий: {counts['low']} | Средний: {counts['medium']} | Высокий: {counts['high']}",
        "\nФакторы риска:",
    ]
    for factor, label in FACTORS.items():
        lines.append(f"{label.capitalize()}: {report.factor_counts[factor.value]}")
    lines.append(f"\nЗаблокировано из-за высокого риска: {len(report.blocked)}")
    for tx in report.blocked:
        lines.append(
            f"#{tx.number:02d} {tx.full_name}: {tx.amount:.2f} {tx.currency} | "
            f"{_reasons(tx.factors)}"
        )
    if report.clients:
        lines.append("\nПереводы отправителей (низкий / средний / высокий риск):")
        for client in report.clients:
            lines.append(
                f"{client.full_name}: {client.low} / {client.medium} / {client.high}"
            )
    lines.append(f"\nОшибок за все попытки: {sum(report.error_counts.values())}")
    for reason, count in report.error_counts.items():
        lines.append(f"{reason}: {count}")
    return "\n".join(lines)


def _reasons(factors: tuple[RiskFactor, ...]) -> str:
    return ", ".join(FACTORS[factor] for factor in factors)


def _amounts(amounts: dict[str, Decimal]) -> str:
    return ", ".join(f"{value:.2f} {code}" for code, value in amounts.items()) or "0.00"
