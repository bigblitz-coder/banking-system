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
