from decimal import Decimal

from src.exceptions import AccountFrozenError, InsufficientFundsError
from src.models import AccountStatus, BankAccount, Currency


def print_balance(account: BankAccount) -> None:
    print(f"Balance: {account.balance:.2f} {account.currency.value}")


def main() -> None:
    print("Банковская система")

    print("\n=== Active account ===")
    active = BankAccount(owner="Greg", currency=Currency.RUB, balance=Decimal(1000))
    print(active)

    deposit_amount = Decimal(500)
    active.deposit(deposit_amount)
    print(f"Deposit: +{deposit_amount:.2f} {active.currency.value}")
    print_balance(active)

    withdrawal_amount = Decimal(200)
    active.withdraw(withdrawal_amount)
    print(f"Withdraw: -{withdrawal_amount:.2f} {active.currency.value}")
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


if __name__ == "__main__":
    main()
