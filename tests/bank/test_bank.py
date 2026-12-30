from datetime import date, datetime
from decimal import Decimal
from unittest.mock import patch
from uuid import uuid4

import pytest

from src.accounts import (
    AccountStatus,
    AssetType,
    BankAccount,
    Currency,
    InvestmentAccount,
    PremiumAccount,
    SavingsAccount,
)
from src.bank import Bank, Client, ClientStatus
from src.exceptions import (
    AccountClosedError,
    AccountError,
    AccountFrozenError,
    ClientError,
    CurrencyValidationError,
    InvalidOperationError,
)

IVAN_PASSWORD = "Test password for Ivan"


@pytest.fixture
def clock():
    with patch("src.bank.service.clock") as clock:
        clock.now.return_value = datetime(2026, 1, 1, 12)
        yield clock


@pytest.fixture
def client() -> Client:
    return Client(
        "Иванов",
        "Иван",
        date(1990, 1, 1),
        "+79991234567",
        "ivan@example.org",
        password=IVAN_PASSWORD,
    )


@pytest.fixture
def bank(clock, client: Client) -> Bank:
    bank = Bank()
    bank.add_client(client)
    return bank


def test_registration_and_lookup(bank: Bank, client: Client) -> None:
    with pytest.raises(ClientError):
        bank.add_client(client)
    with pytest.raises(ClientError):
        bank.open_account(uuid4(), BankAccount, Currency.RUB)
    assert bank._get_client(client.client_id) is client
    assert client.account_numbers == []


@pytest.mark.parametrize("invalid", ["invalid", None])
def test_registration_rejects_non_clients(bank: Bank, invalid) -> None:
    with pytest.raises(ClientError):
        bank.add_client(invalid)
    assert bank.client_count == 1


def test_unknown_client_cannot_log_in(bank: Bank, client: Client) -> None:
    assert bank.authenticate_client(uuid4(), IVAN_PASSWORD) is False
    assert client.failed_login_attempts == 0


def test_successful_login_resets_failed_attempts(bank: Bank, client: Client) -> None:
    for attempt in (1, 2):
        assert bank.authenticate_client(client.client_id, "wrong") is False
        assert client.failed_login_attempts == attempt
    assert bank.authenticate_client(client.client_id, IVAN_PASSWORD) is True
    assert client.failed_login_attempts == 0
    assert client.status is ClientStatus.ACTIVE


def test_login_time_restriction(bank: Bank, client: Client, clock) -> None:
    clock.now.return_value = datetime(2026, 1, 2, 0)
    with pytest.raises(InvalidOperationError):
        bank.authenticate_client(client.client_id, "wrong")
    assert client.failed_login_attempts == 0
    clock.now.return_value = datetime(2026, 1, 2, 4, 59, 59)
    with pytest.raises(InvalidOperationError):
        bank.authenticate_client(uuid4(), IVAN_PASSWORD)
    clock.now.return_value = datetime(2026, 1, 2, 5)
    assert bank.authenticate_client(client.client_id, IVAN_PASSWORD) is True


def test_blocked_client_cannot_log_in_or_open_or_close_account(
    bank: Bank, client: Client
) -> None:
    account = bank.open_account(client.client_id, BankAccount, Currency.RUB)
    for _ in range(Client.MAX_LOGIN_ATTEMPTS):
        assert bank.authenticate_client(client.client_id, "wrong") is False
    assert client.status is ClientStatus.BLOCKED
    assert bank.authenticate_client(client.client_id, IVAN_PASSWORD) is False
    assert client.failed_login_attempts == Client.MAX_LOGIN_ATTEMPTS
    with pytest.raises(ClientError):
        bank.open_account(client.client_id, BankAccount, Currency.RUB)
    with pytest.raises(ClientError):
        bank.close_account(account.account_number)
    assert client.account_numbers == [account.account_number]
    assert account.status is AccountStatus.ACTIVE


@pytest.mark.parametrize("status", [AccountStatus.CLOSED, AccountStatus.FROZEN])
def test_new_account_must_be_active(bank: Bank, client: Client, status) -> None:
    with pytest.raises(InvalidOperationError):
        bank.open_account(client.client_id, BankAccount, Currency.RUB, status=status)
    assert client.account_numbers == []


@pytest.mark.parametrize("account_type", ["BankAccount", Client])
def test_reject_invalid_account_type(bank: Bank, client: Client, account_type) -> None:
    with pytest.raises(InvalidOperationError):
        bank.open_account(client.client_id, account_type, Currency.RUB)
    assert client.account_numbers == []


def test_close_keeps_number_reserved_for_original_owner(
    bank: Bank, client: Client
) -> None:
    other = Client(
        "Иванов",
        "Иван",
        date(1991, 1, 1),
        "+79991112233",
        "other@example.org",
        password="Test password for another Ivan",
    )
    bank.add_client(other)
    number = "001234567890"
    account = bank.open_account(
        client.client_id, BankAccount, Currency.RUB, account_number=number
    )
    second = bank.open_account(other.client_id, BankAccount, Currency.RUB)
    assert account.owner == second.owner
    assert bank.close_account(number) == Decimal(0)
    assert account.status is AccountStatus.CLOSED
    assert client.account_numbers == []
    assert other.account_numbers == [second.account_number]
    with pytest.raises(AccountClosedError):
        bank.close_account(number)
    with pytest.raises(AccountError, match="already exists"):
        bank.open_account(
            other.client_id, BankAccount, Currency.RUB, account_number=number
        )
    assert bank._get_account(number) is account
    assert other.account_numbers == [second.account_number]


def test_savings_pays_minimum_once_on_close(bank: Bank, client: Client) -> None:
    account = bank.open_account(
        client.client_id,
        SavingsAccount,
        Currency.RUB,
        Decimal(1500),
        min_balance=Decimal(1000),
        monthly_rate=Decimal("0.02"),
    )
    number = account.account_number
    with pytest.raises(InvalidOperationError):
        bank.close_account(number)
    assert account.balance == Decimal(1500)
    account.withdraw(Decimal(500))
    bank.freeze_account(number)
    with pytest.raises(AccountFrozenError):
        bank.close_account(number)
    assert account.balance == Decimal(1000)
    bank.unfreeze_account(number)
    assert bank.close_account(number) == Decimal(1000)
    assert account.balance == 0 and account.status is AccountStatus.CLOSED
    assert client.account_numbers == []
    with pytest.raises(AccountClosedError):
        bank.close_account(number)


def test_cannot_close_with_money_debt_or_investments(
    bank: Bank, client: Client
) -> None:
    regular = bank.open_account(client.client_id, BankAccount, Currency.RUB, Decimal(1))
    premium = bank.open_account(
        client.client_id,
        PremiumAccount,
        Currency.RUB,
        overdraft_limit=Decimal(500),
        withdrawal_fee=Decimal(10),
    )
    premium.withdraw(Decimal(100))
    investment = bank.open_account(
        client.client_id, InvestmentAccount, Currency.RUB, Decimal(200)
    )
    assert isinstance(investment, InvestmentAccount)
    investment.invest(AssetType.ETF, Decimal(200))
    numbers = client.account_numbers
    for account in (regular, premium, investment):
        before = account.balance
        with pytest.raises(InvalidOperationError):
            bank.close_account(account.account_number)
        assert account.status is AccountStatus.ACTIVE
        assert account.balance == before
        assert client.account_numbers == numbers
    assert investment.portfolio_value == Decimal(200)


def test_search_accounts_by_status(bank: Bank, client: Client) -> None:
    assert bank.client_count == 1 and bank.account_count == 0
    active = bank.open_account(client.client_id, BankAccount, Currency.RUB)
    frozen = bank.open_account(client.client_id, BankAccount, Currency.USD)
    closed = bank.open_account(client.client_id, BankAccount, Currency.RUB)
    assert bank.search_accounts(AccountStatus.FROZEN) == []

    bank.freeze_account(frozen.account_number)
    bank.close_account(closed.account_number)
    assert bank.account_count == 3
    assert bank.accounts == (active, frozen, closed)
    assert bank.search_accounts(AccountStatus.ACTIVE) == [active]
    assert bank.search_accounts(AccountStatus.FROZEN) == [frozen]
    assert bank.search_accounts(AccountStatus.CLOSED) == [closed]


def test_clients_ranking_by_currency(bank: Bank, client: Client) -> None:
    other = Client(
        "Антонова",
        "Анна",
        date(1989, 6, 1),
        "+79995556677",
        "anna@example.org",
        password="Test password for Anna",
    )
    bank.add_client(other)
    bank.open_account(client.client_id, BankAccount, Currency.RUB, Decimal(100))
    bank.open_account(other.client_id, BankAccount, Currency.RUB, Decimal(60))
    bank.open_account(other.client_id, BankAccount, Currency.RUB, Decimal(70))
    bank.open_account(client.client_id, BankAccount, Currency.USD, Decimal(20))

    assert bank.get_clients_ranking() == [other, client]
    assert bank.get_clients_ranking(Currency.USD) == [client, other]


def test_total_balance_by_currency_and_client(bank: Bank, client: Client) -> None:
    assert bank.get_total_balance() == Decimal(0)
    other = Client(
        "Антонова",
        "Анна",
        date(1989, 6, 1),
        "+79995556677",
        "anna@example.org",
        password="Test password for Anna",
    )
    bank.add_client(other)
    frozen = bank.open_account(
        client.client_id, BankAccount, Currency.RUB, Decimal(500)
    )
    bank.freeze_account(frozen.account_number)
    bank.open_account(client.client_id, BankAccount, Currency.USD, Decimal(20))
    premium = bank.open_account(
        other.client_id,
        PremiumAccount,
        Currency.RUB,
        overdraft_limit=Decimal(500),
        withdrawal_fee=Decimal(10),
    )
    premium.withdraw(Decimal(100))
    investment = bank.open_account(
        other.client_id, InvestmentAccount, Currency.RUB, Decimal(100)
    )
    assert isinstance(investment, InvestmentAccount)
    investment.invest(AssetType.ETF, Decimal(80))
    assert bank.get_total_balance() == Decimal(410)
    assert bank.get_total_balance(client_id=client.client_id) == Decimal(500)
    assert bank.get_total_balance(client_id=other.client_id) == Decimal(-90)
    assert bank.get_total_balance(Currency.USD) == Decimal(20)
    assert bank.get_total_balance(Currency.EUR) == Decimal(0)
    with pytest.raises(ClientError):
        bank.get_total_balance(client_id=uuid4())


@pytest.mark.parametrize("currency", ["RUB", None])
def test_total_balance_requires_currency_enum(bank: Bank, currency) -> None:
    with pytest.raises(
        CurrencyValidationError, match="^Currency must be an instance of Currency$"
    ):
        bank.get_total_balance(currency)


def test_night_restrictions_preserve_state(bank: Bank, client: Client, clock) -> None:
    account = bank.open_account(client.client_id, BankAccount, Currency.RUB)
    clock.now.return_value = datetime(2026, 1, 2, 0)
    with pytest.raises(InvalidOperationError):
        bank.add_client(client)
    with pytest.raises(InvalidOperationError):
        bank.open_account(client.client_id, BankAccount, Currency.RUB)
    with pytest.raises(InvalidOperationError):
        bank.close_account(account.account_number)
    assert account.status is AccountStatus.ACTIVE
    assert client.account_numbers == [account.account_number]
    clock.now.return_value = datetime(2026, 1, 2, 5)
    bank.close_account(account.account_number)
    assert account.status is AccountStatus.CLOSED


def test_freeze_and_unfreeze_account(bank: Bank, client: Client) -> None:
    account = bank.open_account(
        client.client_id, BankAccount, Currency.RUB, Decimal(1000)
    )
    number = account.account_number
    bank.freeze_account(number)
    assert account.status is AccountStatus.FROZEN
    with pytest.raises(AccountFrozenError):
        account.withdraw(Decimal(100))
    with pytest.raises(AccountFrozenError):
        bank.freeze_account(number)

    bank.unfreeze_account(number)
    assert account.status is AccountStatus.ACTIVE
    with pytest.raises(InvalidOperationError):
        bank.unfreeze_account(number)
    assert account.balance == Decimal(1000)
    assert client.account_numbers == [number]


@pytest.mark.parametrize(
    "operation", [Bank.freeze_account, Bank.unfreeze_account, Bank.close_account]
)
def test_operation_time_is_checked_before_account_lookup(operation, clock) -> None:
    bank = Bank()
    clock.now.return_value = datetime(2026, 1, 1, 4, 59)
    with pytest.raises(InvalidOperationError):
        operation(bank, "000000000001")
    clock.now.return_value = datetime(2026, 1, 1, 5)
    with pytest.raises(AccountError, match="Account not found"):
        operation(bank, "000000000001")
