class DomainError(Exception):
    """Нарушение правила предметной области."""


class NotFound(DomainError):
    pass


class Conflict(DomainError):
    pass


class Invalid(DomainError):
    pass
