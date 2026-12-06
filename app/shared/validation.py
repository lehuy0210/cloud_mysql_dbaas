"""Adapters for turning request-model errors into application validation errors."""

from pydantic import ValidationError as PydanticValidationError

from app.shared.exceptions import ValidationError


def translate_pydantic_error(error: PydanticValidationError, message: str) -> ValidationError:
    """Convert Pydantic issues into the API's standard validation error shape."""
    details = [
        {
            "field": ".".join(str(part) for part in item["loc"]),
            "issue": item["msg"].removeprefix("Value error, "),
        }
        for item in error.errors()
    ]
    return ValidationError(details[0]["issue"] if len(details) == 1 else message, details=details)
