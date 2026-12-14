"""Errors the GUI shows to the user as plain messages."""


class AppError(Exception):
    """Base class: a message meant for the person using the program."""


class ValidationError(AppError):
    """Input or business rule violated."""


class PermissionDenied(AppError):
    """The user's role does not allow this."""


class LockError(AppError):
    """The patient record is not reserved for this user."""
