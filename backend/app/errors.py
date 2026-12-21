"""Domain errors raised by services; mapped to HTTP status codes in main.py
so services stay independent of FastAPI."""


class DomainError(Exception):
    status_code = 400

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


class NotFound(DomainError):
    status_code = 404


class Gone(DomainError):
    status_code = 410


class Forbidden(DomainError):
    status_code = 403


class Conflict(DomainError):
    status_code = 409


class Invalid(DomainError):
    status_code = 422


class Unauthorized(DomainError):
    status_code = 401


class TooLarge(DomainError):
    status_code = 413
