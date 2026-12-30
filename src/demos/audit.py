from datetime import date
from decimal import Decimal
from secrets import token_urlsafe

from src.accounts import AccountStatus, BankAccount, Currency
from src.audit import AuditLog
from src.bank import Bank, Client
from src.transactions import Transaction
from src.transactions.processor import TransactionProcessor
from src.transactions.queue import TransactionQueue


def demo_audit() -> AuditLog:
    print("\n=== Transfer audit ===")
    bank = Bank()
    client = Client(
        "Орлов",
        "Максим",
        date(1990, 5, 15),
        "+79991234569",
        "maxim@example.org",
        password=token_urlsafe(16),
    )
    bank.add_client(client)
    sender = bank.open_account(
        client.client_id, BankAccount, Currency.RUB, Decimal(150000)
    )
    anna = BankAccount("Анна", Currency.RUB)
    oleg = BankAccount("Олег", Currency.RUB)
    frozen = BankAccount("Ирина", Currency.RUB, status=AccountStatus.FROZEN)
    queue = TransactionQueue()
    for recipient, amount in (
        (anna, 500),
        (anna, 250),
        (oleg, 100000),
        (frozen, 50),
        (oleg, 300),
        (anna, 100),
    ):
        queue.add(Transaction(sender, recipient, Decimal(amount)))

    TransactionProcessor().process_ready(queue)
    audit = bank.audit_log
    for entry in audit.filter():
        reasons = ", ".join(factor.value for factor in entry.factors) or "none"
        print(
            f"{entry.amount:.2f} {entry.currency.value}: {entry.status.value}, "
            f"risk: {entry.risk.value}, factors: {reasons}"
        )
    print(f"Suspicious transfers: {len(audit.suspicious_transactions())}")
    profile = audit.client_risk_profile(client.client_id)
    print(
        "Risk profile:",
        ", ".join(f"{level.value}: {count}" for level, count in profile.items()),
    )
    print("Errors by reason:")
    for reason, count in audit.error_statistics().most_common():
        print(f"  {reason}: {count}")
    return audit
