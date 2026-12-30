from datetime import date
from decimal import Decimal
from secrets import token_urlsafe

from src.accounts import (
    AccountStatus,
    BankAccount,
    Currency,
    InvestmentAccount,
    PremiumAccount,
    SavingsAccount,
)
from src.bank import Bank, Client


def create_bank() -> tuple[Bank, dict[str, Client], dict[str, BankAccount]]:
    bank = Bank()
    clients: dict[str, Client] = {}
    accounts: dict[str, BankAccount] = {}

    def open_account(
        key: str,
        owner: str,
        kind: type[BankAccount],
        balance: int,
        currency: Currency = Currency.RUB,
        **options: Decimal,
    ) -> None:
        accounts[key] = bank.open_account(
            clients[owner].client_id,
            kind,
            currency,
            Decimal(balance),
            status=AccountStatus.ACTIVE,
            account_number=f"{1001 + len(accounts):012d}",
            **options,
        )

    for key, last_name, first_name, balance in (
        ("ivan", "Иванов", "Иван", 50_000),
        ("anna", "Петрова", "Анна", 160_000),
        ("oleg", "Смирнов", "Олег", 25_000),
        ("maria", "Соколова", "Мария", 90_000),
        ("pavel", "Лебедев", "Павел", 140_000),
        ("olga", "Волкова", "Ольга", 72_000),
        ("maxim", "Орлов", "Максим", 39_000),
        ("irina", "Белова", "Ирина", 30_000),
    ):
        client = Client(
            last_name,
            first_name,
            date(1990, 5, 15),
            f"+7900000{len(clients):04d}",
            f"{key}@example.org",
            password=token_urlsafe(16),
        )
        bank.add_client(client)
        clients[key] = client
        open_account(key, key, BankAccount, balance)

    open_account(
        "savings",
        "ivan",
        SavingsAccount,
        120_000,
        min_balance=Decimal(10_000),
        monthly_rate=Decimal("0.01"),
    )
    open_account(
        "premium",
        "anna",
        PremiumAccount,
        50_000,
        overdraft_limit=Decimal(5000),
        withdrawal_fee=Decimal(25),
    )
    open_account("usd", "maria", InvestmentAccount, 2000, Currency.USD)
    open_account("eur", "maxim", BankAccount, 1500, Currency.EUR)
    bank.freeze_account(accounts["irina"].account_number)
    return bank, clients, accounts
