"""Consistent application error hierarchy.

Every API error is serialized as:
    {"error": {"code": "SOME_CODE", "message": "Human readable"}}

Stack traces are never exposed to clients; unexpected exceptions are
logged server-side and returned as INTERNAL_ERROR.
"""
from typing import Any


class AppError(Exception):
    status_code = 500
    code = "INTERNAL_ERROR"

    def __init__(self, message: str = "An unexpected error occurred", *, details: Any = None):
        super().__init__(message)
        self.message = message
        self.details = details

    def to_payload(self) -> dict:
        body: dict[str, Any] = {"code": self.code, "message": self.message}
        if self.details is not None:
            body["details"] = self.details
        return {"error": body}


class NotFoundError(AppError):
    status_code = 404
    code = "RESOURCE_NOT_FOUND"


class ValidationFailedError(AppError):
    status_code = 422
    code = "VALIDATION_FAILED"


class UnauthorizedError(AppError):
    status_code = 401
    code = "UNAUTHORIZED"


class ForbiddenError(AppError):
    status_code = 403
    code = "FORBIDDEN"


class ConflictError(AppError):
    status_code = 409
    code = "CONFLICT"


class RateLimitedError(AppError):
    status_code = 429
    code = "RATE_LIMITED"


class BadRequestError(AppError):
    status_code = 400
    code = "BAD_REQUEST"


class AIUnavailableError(AppError):
    status_code = 503
    code = "AI_UNAVAILABLE"
