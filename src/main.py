from decimal import Decimal

from src.exceptions import AccountFrozenError, InsufficientFundsError
from src.models import (
    AccountStatus,
    AssetType,
    BankAccount,
    Currency,
    InvestmentAccount,
    PremiumAccount,
    SavingsAccount,
)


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
    except AccountFrozenError:
        print("Deposit failed: Account is frozen")

    try:
        frozen.withdraw(withdrawal_amount)
    except AccountFrozenError:
        print("Withdraw failed: Account is frozen")
    print_balance(frozen)

    print("\n=== Insufficient funds ===")
    try:
        active.withdraw(Decimal(2000))
    except InsufficientFundsError:
        print("Withdraw failed: Insufficient funds")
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


def main() -> None:
    print("Банковская система")
    demo_bank_account()
    demo_withdrawals()
    demo_special_operations()


if __name__ == "__main__":
    main()
