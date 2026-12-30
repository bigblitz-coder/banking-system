from src.demos.accounts import (
    demo_bank_account,
    demo_special_operations,
    demo_withdrawals,
)
from src.demos.audit import demo_audit
from src.demos.bank import demo_bank
from src.demos.transactions import demo_transactions
from src.exceptions import InvalidOperationError


def main() -> None:
    print("Банковская система")
    demo_bank_account()
    demo_withdrawals()
    demo_special_operations()
    try:
        demo_bank()
        demo_transactions()
        demo_audit()
    except InvalidOperationError as error:
        print(f"Bank operation rejected: {error}")


if __name__ == "__main__":
    main()
