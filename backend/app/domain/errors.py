from __future__ import annotations


class AppError(Exception):
    """Base class for all domain exceptions."""

    code: str = "INTERNAL_ERROR"
    status_code: int = 500
    message: str = "An unexpected error occurred."

    def __init__(self, message: str | None = None) -> None:
        self.message = message or self.__class__.message
        super().__init__(self.message)


class NotFoundError(AppError):
    code = "NOT_FOUND"
    status_code = 404
    message = "The requested resource was not found."


class UnauthenticatedError(AppError):
    code = "UNAUTHENTICATED"
    status_code = 401
    message = "Authentication is required."


class PermissionDeniedError(AppError):
    code = "PERMISSION_DENIED"
    status_code = 403
    message = "You do not have permission to perform this action."


class ValidationDomainError(AppError):
    code = "VALIDATION_ERROR"
    status_code = 422
    message = "The request contains invalid data."


class ToolFailureError(AppError):
    code = "TOOL_FAILURE"
    status_code = 503
    message = "A tool call failed."


class ExternalServiceError(AppError):
    code = "EXTERNAL_SERVICE_ERROR"
    status_code = 502
    message = "An external service returned an error."


class ModelUnavailableError(AppError):
    code = "MODEL_UNAVAILABLE"
    status_code = 503
    message = "The model service is temporarily unavailable."
