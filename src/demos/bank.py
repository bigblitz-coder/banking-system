from datetime import date
from decimal import Decimal
from secrets import token_urlsafe

from src.accounts import AccountStatus, BankAccount, Currency, SavingsAccount
from src.bank import Bank, Client


def demo_bank() -> None:
    print("\n=== Bank and clients ===")
    bank = Bank()
    ivan_password = token_urlsafe(16)
    ivan = Client(
        "Иванов",
        "Иван",
        date(1990, 5, 15),
        "+79991234567",
        "ivan@example.org",
        password=ivan_password,
    )
    anna = Client(
        "Петрова",
        "Анна",
        date(1992, 8, 1),
        "+79991234568",
        "anna@example.org",
        password=token_urlsafe(16),
    )
    bank.add_client(ivan)
    bank.add_client(anna)
    if not bank.authenticate_client(ivan.client_id, ivan_password):
        print(f"{ivan.full_name}: login failed")
        return
    print(f"{ivan.full_name}: login successful")

    regular = bank.open_account(
        ivan.client_id, BankAccount, Currency.RUB, Decimal(1200)
    )
    savings = bank.open_account(
        ivan.client_id,
        SavingsAccount,
        Currency.RUB,
        Decimal(500),
        min_balance=Decimal(500),
        monthly_rate=Decimal("0.01"),
    )
    bank.open_account(anna.client_id, BankAccount, Currency.RUB, Decimal(800))
    bank.freeze_account(regular.account_number)
    print(f"Frozen accounts: {len(bank.search_accounts(AccountStatus.FROZEN))}")
    print(
        f"{ivan.full_name}: {regular.status.value}, available: {regular.available_balance:.2f} RUB"
    )
    bank.unfreeze_account(regular.account_number)
    print(
        f"{ivan.full_name}: {regular.status.value}, available: {regular.available_balance:.2f} RUB"
    )
    print(f"Bank total before closing: {bank.get_total_balance():.2f} RUB")
    payout = bank.close_account(savings.account_number)
    print(f"Savings payout: {payout:.2f} RUB")
    print("Ranking by RUB balance:")
    for client in bank.get_clients_ranking():
        balance = bank.get_total_balance(client_id=client.client_id)
        print(f"{client.full_name}: {balance:.2f} RUB")
    print(f"Bank total after closing: {bank.get_total_balance():.2f} RUB")

    for attempt in range(1, Client.MAX_LOGIN_ATTEMPTS + 1):
        success = bank.authenticate_client(anna.client_id, "wrong password")
        result = "successful" if success else "failed"
        print(f"{anna.full_name}: login attempt {attempt} {result}")
    print(f"{anna.full_name}: {anna.status.value}")
