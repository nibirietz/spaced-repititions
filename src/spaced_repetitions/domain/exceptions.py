"""Domain exception hierarchy."""


class DomainError(Exception):
    """Base error for domain and repository failures."""


class NotFoundError(DomainError):
    """Raised when a requested entity does not exist."""


class ConflictError(DomainError):
    """Raised when a uniqueness or integrity constraint is violated."""


class ValidationError(DomainError):
    """Raised when domain invariants are violated."""


class StorageError(DomainError):
    """Raised when reading or writing card Markdown files fails."""
