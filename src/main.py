from datetime import date
from decimal import Decimal
from secrets import token_urlsafe

from src.accounts import (
    AccountStatus,
    AssetType,
    BankAccount,
    Currency,
    InvestmentAccount,
    PremiumAccount,
    SavingsAccount,
)
from src.bank import Bank
from src.client import Client
from src.exceptions import (
    AccountFrozenError,
    InsufficientFundsError,
    InvalidOperationError,
)
from src.transaction_processor import TransactionProcessor
from src.transaction_queue import TransactionQueue
from src.transactions import Transaction, TransactionPriority, TransactionType


def print_balance(account: BankAccount) -> None:
    print(f"Balance: {account.balance:.2f} {account.currency.value}")


def demo_bank_account() -> None:
    print("\n=== Active account ===")
    active = BankAccount(owner="Greg", currency=Currency.RUB, balance=Decimal(1000))
    print(active)

    deposit_amount = Decimal(500)
    active.deposit(deposit_amount)
    print(f"Deposit: +{deposit_amount:.2f} {active.currency.value}")
    print_balance(active)

    withdrawal_amount = Decimal(200)
    before = active.balance
    active.withdraw(withdrawal_amount)
    fee = before - active.balance - withdrawal_amount
    print(f"Withdraw: {withdrawal_amount:.2f} RUB, fee: {fee:.2f} RUB")
    print_balance(active)

    print("\n=== Frozen account ===")
    frozen = BankAccount(
        owner="Alex",
        currency=Currency.RUB,
        balance=Decimal(1000),
        status=AccountStatus.FROZEN,
    )
    print(frozen)

    try:
        frozen.deposit(deposit_amount)
    except AccountFrozenError as error:
        print(f"Deposit failed: {error}")

    try:
        frozen.withdraw(withdrawal_amount)
    except AccountFrozenError as error:
        print(f"Withdraw failed: {error}")
    print_balance(frozen)

    print("\n=== Insufficient funds ===")
    try:
        active.withdraw(Decimal(2000))
    except InsufficientFundsError as error:
        print(f"Withdraw failed: {error}")
    print_balance(active)


def demo_withdrawals() -> None:
    initial = Decimal(1000)
    amount = Decimal(900)
    print(f"\n=== Withdraw {amount:.2f} RUB from each account ===")
    investment = InvestmentAccount("Anna", Currency.RUB, initial)
    investment.invest(AssetType.ETF, Decimal(300))
    print(f"Each account started with {initial:.2f} RUB.")
    print(f"Anna invested {investment.portfolio_value:.2f} RUB in ETF.")

    accounts: list[BankAccount] = [
        BankAccount("Max", Currency.RUB, initial),
        SavingsAccount(
            "Ira",
            Currency.RUB,
            initial,
            min_balance=Decimal(100),
            monthly_rate=Decimal("0.01"),
        ),
        PremiumAccount(
            "Leo",
            Currency.RUB,
            initial,
            overdraft_limit=Decimal(500),
            withdrawal_fee=Decimal(150),
        ),
        investment,
    ]
    for account in accounts:
        try:
            account.withdraw(amount)
        except InsufficientFundsError as error:
            print(f"Withdraw failed: {error}")
        print(account.get_account_info())


def demo_special_operations() -> None:
    print("\n=== Monthly interest ===")
    savings = SavingsAccount(
        "Bob",
        currency=Currency.RUB,
        balance=Decimal(10000),
        min_balance=Decimal(2000),
        monthly_rate=Decimal("0.02"),
    )

    print_balance(savings)
    savings.apply_monthly_interest()
    print(savings.get_account_info())

    print("\n=== Repay overdraft ===")
    premium = PremiumAccount(
        "Eva",
        Currency.RUB,
        Decimal(500),
        overdraft_limit=Decimal(1000),
        withdrawal_fee=Decimal(25),
    )
    print(premium)
    premium.withdraw(Decimal(700))
    print("After withdrawing 700 RUB:")
    print_balance(premium)
    premium.deposit(Decimal(225))
    print("After depositing 225 RUB:")
    print_balance(premium)

    print("\n=== Investment portfolio ===")
    investment = InvestmentAccount("Dan", Currency.RUB, Decimal(100000))
    investment.invest(AssetType.STOCKS, Decimal(30000))
    investment.invest(AssetType.BONDS, Decimal(20000))
    investment.invest(AssetType.ETF, Decimal(10000))
    rates = {
        AssetType.STOCKS: Decimal("0.10"),
        AssetType.BONDS: Decimal("0.04"),
        AssetType.ETF: Decimal("0.07"),
    }
    for asset, amount in investment.portfolio.items():
        print(f"{asset.name}: {amount:.2f} RUB at {rates[asset]:.0%}")
    print(investment.get_account_info())
    growth = investment.project_yearly_growth(rates)
    print(f"Projected yearly growth: {growth:.2f} RUB")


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


def demo_transactions() -> None:
    print("\n=== Transaction queue ===")
    ivan = BankAccount("Иван", Currency.RUB, Decimal(1000))
    anna = BankAccount("Анна", Currency.RUB, Decimal(100))
    usd = BankAccount("Мария", Currency.USD, Decimal(10))
    external = BankAccount("Олег", Currency.RUB)
    frozen = BankAccount("Ирина", Currency.RUB, Decimal(100), AccountStatus.FROZEN)
    premium = PremiumAccount(
        "Павел", Currency.RUB, overdraft_limit=Decimal(300), withdrawal_fee=Decimal(25)
    )
    savings = SavingsAccount(
        "Ольга",
        Currency.RUB,
        Decimal(600),
        min_balance=Decimal(500),
        monthly_rate=Decimal("0.01"),
    )
    queue = TransactionQueue()
    for transaction in (
        Transaction(ivan, anna, Decimal(100)),
        Transaction(
            ivan, external, Decimal(200), transaction_type=TransactionType.EXTERNAL
        ),
        Transaction(premium, anna, Decimal(100)),
        Transaction(premium, ivan, Decimal(50)),
        Transaction(savings, anna, Decimal(100)),
        Transaction(savings, anna, Decimal(1)),
        Transaction(ivan, frozen, Decimal(10)),
        Transaction(frozen, ivan, Decimal(10)),
        Transaction(anna, ivan, Decimal(50)),
        Transaction(usd, anna, Decimal(10), priority=TransactionPriority.HIGH),
    ):
        queue.add(transaction)

    processor = TransactionProcessor()
    processor.set_rate(Currency.USD, Currency.RUB, Decimal(90))
    print(f"Queued: {len(queue)}")
    for index, transaction in enumerate(processor.process_ready(queue), start=1):
        reason = f": {transaction.failure_reason}" if transaction.failure_reason else ""
        print(
            f"{index}. {transaction.sender.owner} -> {transaction.recipient.owner}: "
            f"{transaction.amount:.2f} {transaction.currency.value}, "
            f"fee: {transaction.fee:.2f}, {transaction.status.value}{reason}"
        )
        if (
            transaction.currency is not transaction.recipient.currency
            and transaction.credited_amount
        ):
            print(
                f"   Credited: {transaction.credited_amount:.2f} {transaction.recipient.currency.value}"
            )
    print(f"Remaining in queue: {len(queue)}")


def main() -> None:
    print("Банковская система")
    demo_bank_account()
    demo_withdrawals()
    demo_special_operations()
    try:
        demo_bank()
        demo_transactions()
    except InvalidOperationError as error:
        print(f"Bank operation rejected: {error}")


if __name__ == "__main__":
    main()
