import logging
import re
from datetime import date
from enum import Enum
from hashlib import pbkdf2_hmac
from secrets import compare_digest, token_bytes
from uuid import UUID, uuid4

from src.exceptions import (
    ClientAgeValidationError,
    ClientContactValidationError,
    ClientNameValidationError,
    ClientPasswordValidationError,
    ClientStatusValidationError,
)


class ClientStatus(Enum):
    ACTIVE = "active"
    BLOCKED = "blocked"


class Client:
    MAX_LOGIN_ATTEMPTS = 3

    def __init__(
        self,
        last_name: str,
        first_name: str,
        birth_date: date,
        phone: str,
        email: str,
        *,
        password: str,
        patronymic: str | None = None,
        status: ClientStatus = ClientStatus.ACTIVE,
    ) -> None:
        last_name = self._validate_name(last_name, field="Last name")
        first_name = self._validate_name(first_name, field="First name")
        if patronymic is not None:
            patronymic = self._validate_name(patronymic, field="Patronymic")
        self._validate_age(birth_date)
        phone = self._validate_phone(phone)
        email = self._validate_email(email)
        if not isinstance(status, ClientStatus):
            raise ClientStatusValidationError(
                "Client status must be an instance of ClientStatus"
            )

        self._salt, self._password_hash = self._prepare_password(password)
        self._last_name = last_name
        self._first_name = first_name
        self._patronymic = patronymic
        self._birth_date = birth_date
        self._phone = phone
        self._email = email
        self._status = status
        self._client_id = uuid4()
        self._account_numbers: list[str] = []
        self._failed_login_attempts = 0

    @property
    def client_id(self) -> UUID:
        return self._client_id

    @property
    def last_name(self) -> str:
        return self._last_name

    @property
    def first_name(self) -> str:
        return self._first_name

    @property
    def patronymic(self) -> str | None:
        return self._patronymic

    @property
    def full_name(self) -> str:
        name = f"{self.last_name} {self.first_name}"
        if self.patronymic is not None:
            name += f" {self.patronymic}"
        return name

    @property
    def birth_date(self) -> date:
        return self._birth_date

    @property
    def age(self) -> int:
        return self._calculate_age(self.birth_date)

    @property
    def phone(self) -> str:
        return self._phone

    @property
    def email(self) -> str:
        return self._email

    @property
    def status(self) -> ClientStatus:
        return self._status

    @property
    def failed_login_attempts(self) -> int:
        return self._failed_login_attempts

    @property
    def account_numbers(self) -> list[str]:
        return self._account_numbers.copy()

    def _add_account_number(self, account_number: str) -> None:
        if account_number not in self._account_numbers:
            self._account_numbers.append(account_number)

    def _remove_account_number(self, account_number: str) -> None:
        if account_number in self._account_numbers:
            self._account_numbers.remove(account_number)

    def _verify_password(self, password: str) -> bool:
        if not isinstance(password, str):
            return False
        return compare_digest(
            self._password_hash, Client._hash_password(password, self._salt)
        )

    def _register_failed_login(self) -> None:
        self._failed_login_attempts += 1
        if (
            self._failed_login_attempts >= self.MAX_LOGIN_ATTEMPTS
            and self.status is ClientStatus.ACTIVE
        ):
            self._status = ClientStatus.BLOCKED
            logging.getLogger(__name__).warning(
                "Suspicious activity: client %s blocked after %d failed login attempts",
                self.client_id,
                self.failed_login_attempts,
            )

    def _reset_failed_login_attempts(self) -> None:
        self._failed_login_attempts = 0

    @staticmethod
    def _validate_name(name: str, *, field: str = "Name") -> str:
        if not isinstance(name, str):
            raise ClientNameValidationError(f"{field} must be a string")
        name = name.strip()
        if not name:
            raise ClientNameValidationError(f"{field} must not be empty")
        return name

    @staticmethod
    def _validate_age(birth_date: date) -> None:
        if not isinstance(birth_date, date):
            raise ClientAgeValidationError("Birth date must be a date")
        age = Client._calculate_age(birth_date)
        if age < 18:
            raise ClientAgeValidationError("Client must be at least 18 years old")

    @staticmethod
    def _calculate_age(birth_date: date) -> int:
        age = date.today().year - birth_date.year
        if (date.today().month, date.today().day) < (birth_date.month, birth_date.day):
            age -= 1
        return age

    @staticmethod
    def _validate_phone(phone: str) -> str:
        if not isinstance(phone, str):
            raise ClientContactValidationError("Phone number must be a string")
        phone = phone.strip()
        if not re.fullmatch(r"\+[0-9]{10,15}", phone):
            raise ClientContactValidationError(
                "Phone number must start with '+' followed by 10 to 15 digits"
            )
        return phone

    @staticmethod
    def _validate_email(email: str) -> str:
        if not isinstance(email, str):
            raise ClientContactValidationError("Email address must be a string")
        email = email.strip()
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
            raise ClientContactValidationError("Email address must have a valid format")
        return email

    @staticmethod
    def _prepare_password(password: str) -> tuple[bytes, bytes]:
        if not isinstance(password, str) or len(password) < 15:
            raise ClientPasswordValidationError(
                "Password must be a string of at least 15 characters"
            )
        salt = token_bytes(16)
        return salt, Client._hash_password(password, salt)

    @staticmethod
    def _hash_password(password: str, salt: bytes) -> bytes:
        return pbkdf2_hmac("sha256", password.encode(), salt, 600_000)
