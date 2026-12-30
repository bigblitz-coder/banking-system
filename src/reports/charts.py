from datetime import timedelta
from decimal import Decimal

from matplotlib import dates, ticker
from matplotlib.figure import Figure

from .models import BankReport, ClientReport, RiskReport

INK = "#162D43"
MUTED = "#50677B"
TEAL = "#087F79"
RED = "#CA454A"


def risk_distribution(report: RiskReport) -> Figure:
    fig = _figure("Риск переводов", "По последней попытке каждого перевода")
    levels = (
        ("low", "Низкий", TEAL),
        ("medium", "Средний", "#EAAA3C"),
        ("high", "Высокий", RED),
    )
    counts = [report.risk_counts[key] for key, _, _ in levels]
    total = sum(counts)
    if not total:
        return _empty(fig, "Нет переводов с оценкой риска")

    ax = fig.add_axes((0.045, 0.045, 0.45, 0.75))
    ax.pie(
        counts,
        colors=[color for _, _, color in levels],
        startangle=90,
        counterclock=False,
        wedgeprops={"width": 0.32, "edgecolor": "white", "linewidth": 2},
    )
    ax.text(0, 0.04, str(total), ha="center", fontsize=30, color=INK, weight="bold")
    ax.text(0, -0.17, "Всего", ha="center", fontsize=12, color=MUTED)
    for i, ((_, label, color), count) in enumerate(zip(levels, counts)):
        y = 0.58 - 0.16 * i
        fig.text(0.54, y, "●", color=color, fontsize=18, va="center")
        fig.text(0.58, y, label, fontsize=14, color=INK, va="center")
        fig.text(
            0.79,
            y,
            str(count),
            fontsize=15,
            color=INK,
            weight="bold",
            ha="right",
            va="center",
        )
        share = f"{count / total:.1%}".replace(".0%", "%").replace(".", ",")
        fig.text(0.93, y, share, fontsize=13, color=MUTED, ha="right", va="center")
    return fig


def client_balances(report: BankReport) -> Figure:
    ranking = report.ranking
    fig = _figure(
        "Балансы клиентов в рублях",
        "Сумма по всем открытым счетам, включая замороженные",
        height=max(5.5, 1.8 + len(ranking) * 0.46),
    )
    if not ranking:
        return _empty(fig, "В банке нет клиентов")

    ax = fig.add_axes((0.24, 0.06, 0.58, 0.72))
    balances = [float(client.balance_rub) for client in ranking]
    bars = ax.barh(
        range(len(ranking)),
        balances,
        height=0.56,
        color=[TEAL if value >= 0 else RED for value in balances],
    )
    ax.set_yticks(range(len(ranking)), [client.full_name for client in ranking])
    ax.invert_yaxis()
    ax.tick_params(axis="y", colors=INK, length=0, pad=12, labelsize=11)
    ax.xaxis.set_visible(False)
    ax.spines[:].set_visible(False)
    ax.axvline(0, color="#B5C5D0", linewidth=1)
    for bar, client in zip(bars, ranking):
        ax.annotate(
            _money(client.balance_rub),
            (max(0, bar.get_width()), bar.get_y() + bar.get_height() / 2),
            xytext=(9, 0),
            textcoords="offset points",
            va="center",
            color=INK,
            fontsize=11,
            weight="bold",
        )
    return fig


def balance_history(report: ClientReport) -> Figure:
    points = report.balance_history
    title = f"Движение баланса · {report.full_name}"
    if not points:
        return _empty(_figure(title, "Рубли"), "Нет снимков баланса")

    first, last = points[0], points[-1]
    fig = _figure(
        title,
        f"{first.timestamp:%d.%m.%Y}     Начало: {_money(first.balance_rub)} RUB"
        f"     Конец: {_money(last.balance_rub)} RUB",
    )
    ax = fig.add_axes((0.14, 0.14, 0.79, 0.62))
    times = dates.date2num([point.timestamp for point in points])
    balances = [float(point.balance_rub) for point in points]
    margin = max((max(balances) - min(balances)) * 0.15, 0.01)
    bottom = min(balances) - margin
    ax.set_ylim(bottom, max(balances) + margin)
    ax.step(
        times,
        balances,
        where="post",
        color=TEAL,
        linewidth=2.3,
        marker="o",
        markersize=6,
        markeredgecolor="white",
    )
    ax.fill_between(times, balances, bottom, step="post", color=TEAL, alpha=0.08)
    duration = last.timestamp - first.timestamp
    if duration:
        ax.xaxis.set_major_locator(dates.AutoDateLocator(minticks=4, maxticks=7))
    else:
        ax.set_xticks([times[0]])
        second = 1 / dates.SEC_PER_DAY
        ax.set_xlim(times[0] - second, times[0] + second)
    fmt = "%H:%M:%S" if duration < timedelta(minutes=6) else "%H:%M"
    ax.xaxis.set_major_formatter(dates.DateFormatter(fmt))
    ax.yaxis.set_major_locator(ticker.MaxNLocator(6))
    ax.yaxis.set_major_formatter(
        ticker.FuncFormatter(lambda y, _: _money(y).removesuffix(",00"))
    )
    ax.set_axisbelow(True)
    ax.grid(axis="y", color="#DFE7EC")
    ax.spines[:].set_visible(False)
    ax.tick_params(length=0, pad=10, colors=MUTED, labelsize=10)
    return fig


def _figure(title: str, subtitle: str, height: float = 5.5) -> Figure:
    fig = Figure(figsize=(10, height), dpi=150, facecolor="white")
    fig.text(0.06, 0.88, title, fontsize=19, weight="bold", color=INK)
    fig.text(0.06, 0.815, subtitle, fontsize=11, color=MUTED)
    return fig


def _empty(fig: Figure, label: str) -> Figure:
    fig.text(0.5, 0.45, label, ha="center", color=MUTED, fontsize=14)
    return fig


def _money(amount: Decimal | float) -> str:
    return f"{amount:,.2f}".replace(",", " ").replace(".", ",")
