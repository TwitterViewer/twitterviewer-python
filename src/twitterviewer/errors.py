"""Exceptions raised by the SDK."""

from __future__ import annotations

from typing import Any, Optional


class ErrorCode:
    """Values of :attr:`APIError.code`.

    Compare against these constants. ``code`` is a plain string, so a code added to the
    service later still comes through unchanged.
    """

    INVALID_INPUT = "INVALID_INPUT"
    UNAUTHORIZED = "UNAUTHORIZED"
    FORBIDDEN = "FORBIDDEN"
    NOT_FOUND = "NOT_FOUND"
    PROTECTED = "PROTECTED"
    SUSPENDED = "SUSPENDED"
    CONFLICT = "CONFLICT"
    LIMIT_REACHED = "LIMIT_REACHED"
    RATE_LIMITED = "RATE_LIMITED"
    UPSTREAM = "UPSTREAM"
    UNSUPPORTED = "UNSUPPORTED"
    INTERNAL = "INTERNAL"
    TURNSTILE_FAILED = "TURNSTILE_FAILED"
    HUMAN_CHECK_REQUIRED = "HUMAN_CHECK_REQUIRED"
    INVALID_OR_EXPIRED_TOKEN = "INVALID_OR_EXPIRED_TOKEN"
    EMAIL_SEND_FAILED = "EMAIL_SEND_FAILED"
    EMAIL_NOT_CONFIGURED = "EMAIL_NOT_CONFIGURED"
    EMAIL_BLOCKED = "EMAIL_BLOCKED"
    SERVICE_UNAVAILABLE = "SERVICE_UNAVAILABLE"


class TwitterViewerError(Exception):
    """Base class of every error raised by this package."""


class APIError(TwitterViewerError):
    """The server answered with an error status.

    Attributes:
        status: HTTP status code.
        code: One of the :class:`ErrorCode` values. Empty when the response did not come
            from the API itself, for example a gateway error page.
        message: Human readable description. Branch on ``code``, not on this.
        retry_after_sec: Seconds to wait before trying again, when the server says so.
        details: Extra fields, for example ``reason``, ``required`` and ``balance``.
    """

    def __init__(
        self,
        status: int,
        code: str,
        message: str,
        retry_after_sec: Optional[int] = None,
        details: Optional[dict[str, Any]] = None,
    ) -> None:
        super().__init__(status, code, message, retry_after_sec, details)
        self.status = status
        self.code = code
        self.message = message
        self.retry_after_sec = retry_after_sec
        self.details: dict[str, Any] = details or {}

    def __str__(self) -> str:
        label = f"{self.status} {self.code}" if self.code else str(self.status)
        return f"{label}: {self.message}"


class APIConnectionError(TwitterViewerError):
    """No usable response: DNS, TLS, connection or protocol failure."""


class APITimeoutError(APIConnectionError):
    """The request did not finish within the configured timeout."""


class InvalidResponseError(TwitterViewerError):
    """A successful response whose body could not be understood."""
