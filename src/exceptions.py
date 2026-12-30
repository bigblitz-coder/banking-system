class AccountError(Exception):
    pass


class OwnerValidationError(AccountError):
    pass


class CurrencyValidationError(AccountError):
    pass


class BalanceValidationError(AccountError):
    pass


class AccountStatusValidationError(AccountError):
    pass


class AccountNumberValidationError(AccountError):
    pass


class AccountFrozenError(AccountError):
    pass


class AccountClosedError(AccountError):
    pass


class InvalidOperationError(AccountError):
    pass


class InsufficientFundsError(AccountError):
    pass


class ClientError(Exception):
    pass


class ClientNameValidationError(ClientError):
    pass


class ClientAgeValidationError(ClientError):
    pass


class ClientContactValidationError(ClientError):
    pass


class ClientPasswordValidationError(ClientError):
    pass


class ClientStatusValidationError(ClientError):
    pass


class TransactionError(Exception):
    pass


class RateUnavailableError(TransactionError):
    pass
