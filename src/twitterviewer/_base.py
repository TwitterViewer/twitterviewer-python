"""Request building, response parsing and the retry policy shared by both clients."""

from __future__ import annotations

import os
import random
import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Callable, Generic, Optional, TypeVar, Union
from urllib.parse import unquote

import httpx

from ._version import __version__
from .errors import (
    APIConnectionError,
    APIError,
    APITimeoutError,
    InvalidResponseError,
    TwitterViewerError,
)
from .types import (
    ConvertResult,
    CreditBalance,
    Credits,
    PdfDocument,
    RepliesResult,
    TextDocument,
)

DEFAULT_BASE_URL = "https://twitterviewer.ai"
DEFAULT_TIMEOUT = 90.0
DEFAULT_MAX_RETRIES = 2
MAX_RETRY_AFTER_SEC = 120
"""A longer wait asked by the server is not slept through: the error is raised instead."""

_BACKOFF_BASE_SEC = 0.5
_BACKOFF_MAX_SEC = 8.0
_ACCEPT_BY_FORMAT = {
    "json": "application/json",
    "markdown": "text/markdown",
    "obsidian": "text/markdown",
    "text": "text/plain",
    "pdf": "application/pdf",
}
_HANDLE = re.compile(r"[A-Za-z0-9_]{1,15}")
_POST_ID = re.compile(r"[0-9]{1,25}")

T = TypeVar("T")


@dataclass(frozen=True)
class RequestSpec(Generic[T]):
    method: str
    path: str
    parse: Callable[[httpx.Response], T]
    accept: str = "application/json"
    params: Optional[dict[str, str]] = None
    body: Optional[dict[str, Any]] = None


class BaseClient:
    def __init__(
        self,
        api_key: Optional[str],
        base_url: Optional[str],
        timeout: Optional[float],
        max_retries: int,
    ) -> None:
        api_key = api_key or os.environ.get("TWITTERVIEWER_API_KEY")
        if not api_key:
            raise TwitterViewerError(
                "No API key. Pass api_key= or set TWITTERVIEWER_API_KEY. "
                "Create a key at https://twitterviewer.ai/account/api"
            )
        base_url = base_url or os.environ.get("TWITTERVIEWER_BASE_URL") or DEFAULT_BASE_URL
        self._api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.max_retries = max(0, max_retries)

    def _request_kwargs(self, spec: RequestSpec[Any]) -> dict[str, Any]:
        return {
            "method": spec.method,
            "url": self.base_url + spec.path,
            "params": spec.params,
            "json": spec.body,
            "headers": {
                "Authorization": f"Bearer {self._api_key}",
                "Accept": spec.accept,
                "User-Agent": f"twitterviewer-python/{__version__}",
            },
            "timeout": self.timeout,
        }

    def _delay_after_response(self, error: APIError, attempt: int) -> Optional[float]:
        """Seconds to wait before retrying, or None to give up."""
        if attempt >= self.max_retries:
            return None
        # 501 means no data source can serve the request; the server caches that answer.
        if error.status != 429 and (error.status < 500 or error.status == 501):
            return None
        if error.retry_after_sec is None:
            return _backoff(attempt)
        if error.retry_after_sec > MAX_RETRY_AFTER_SEC:
            return None
        return float(error.retry_after_sec)

    def _delay_after_transport_error(self, attempt: int) -> Optional[float]:
        return _backoff(attempt) if attempt < self.max_retries else None


def _backoff(attempt: int) -> float:
    delay = min(_BACKOFF_BASE_SEC * 2.0**attempt, _BACKOFF_MAX_SEC)
    return delay * random.uniform(0.75, 1.0)


def connection_error(error: httpx.HTTPError) -> APIConnectionError:
    if isinstance(error, httpx.TimeoutException):
        return APITimeoutError(f"Request timed out: {error!r}")
    return APIConnectionError(f"Request failed: {error!r}")


def _int(value: Any) -> Optional[int]:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def api_error(response: httpx.Response) -> APIError:
    code = ""
    message = f"HTTP {response.status_code} {response.reason_phrase}".strip()
    retry_after: Optional[int] = None
    details: Optional[dict[str, Any]] = None
    try:
        error = response.json()["error"]
        code = str(error["code"])
        message = str(error.get("message") or message)
        retry_after = _int(error.get("retryAfterSec"))
        if isinstance(error.get("details"), dict):
            details = error["details"]
    except (ValueError, KeyError, TypeError, AttributeError):
        pass  # not an API error body
    if retry_after is None:
        retry_after = _int(response.headers.get("retry-after"))
    return APIError(response.status_code, code, message, retry_after, details)


# Response parsers


def _rate_limit(response: httpx.Response) -> Optional[int]:
    return _int(response.headers.get("x-ratelimit-remaining"))


def _header_credits(response: httpx.Response) -> Optional[Credits]:
    charged = _int(response.headers.get("x-credits-charged"))
    remaining = _int(response.headers.get("x-credits-remaining"))
    if charged is None or remaining is None:
        return None
    return Credits(charged=charged, remaining=remaining)


def _json_parser(
    model: Callable[[Mapping[str, Any], Optional[int]], T],
) -> Callable[[httpx.Response], T]:
    def parse(response: httpx.Response) -> T:
        try:
            return model(response.json(), _rate_limit(response))
        except (ValueError, KeyError, TypeError, AttributeError) as exc:
            raise InvalidResponseError(f"Unexpected response body: {exc!r}") from exc

    return parse


def _expect_content_type(response: httpx.Response, *prefixes: str) -> str:
    content_type = str(response.headers.get("content-type", ""))
    if not content_type.startswith(prefixes):
        raise InvalidResponseError(f"Unexpected content type: {content_type!r}")
    return content_type


def _parse_text(response: httpx.Response) -> TextDocument:
    content_type = _expect_content_type(response, "text/markdown", "text/plain")
    return TextDocument(
        content=response.text,
        content_type=content_type,
        posts_returned=_int(response.headers.get("x-posts-returned")),
        credits=_header_credits(response),
        rate_limit_remaining=_rate_limit(response),
    )


def _filename(disposition: str) -> Optional[str]:
    # filename* carries the title in its own script (RFC 5987); filename is the ASCII fallback.
    match = re.search(r"filename\*=UTF-8''([^;\s]+)", disposition, re.IGNORECASE)
    if match:
        return unquote(match.group(1))
    match = re.search(r'filename="([^"]*)"', disposition)
    return match.group(1) if match else None


def _parse_pdf(response: httpx.Response) -> PdfDocument:
    _expect_content_type(response, "application/pdf")
    return PdfDocument(
        content=response.content,
        filename=_filename(response.headers.get("content-disposition", "")),
        credits=_header_credits(response),
        rate_limit_remaining=_rate_limit(response),
    )


# Operations


def _without_none(values: Mapping[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in values.items() if value is not None}


def _query(values: Mapping[str, Any]) -> dict[str, str]:
    return {
        key: ("true" if value else "false") if isinstance(value, bool) else str(value)
        for key, value in values.items()
        if value is not None
    }


def _check_json_format(format: Optional[str]) -> str:
    format = format or "json"
    if format == "pdf":
        raise ValueError("Use convert_pdf() for PDF output")
    return format


def convert(url: str, format: Optional[str], **options: Any) -> RequestSpec[ConvertResult]:
    return RequestSpec(
        "POST",
        "/api/v1/convert",
        _json_parser(ConvertResult.from_dict),
        body=_without_none({"url": url, "format": _check_json_format(format), **options}),
    )


def convert_by_query(url: str, format: Optional[str], **options: Any) -> RequestSpec[ConvertResult]:
    return RequestSpec(
        "GET",
        "/api/v1/convert",
        _json_parser(ConvertResult.from_dict),
        params=_query({"url": url, "format": _check_json_format(format), **options}),
    )


def convert_text(url: str, format: str, **options: Any) -> RequestSpec[TextDocument]:
    if format not in ("markdown", "obsidian", "text"):
        raise ValueError('format must be "markdown", "obsidian" or "text"')
    return RequestSpec(
        "POST",
        "/api/v1/convert",
        _parse_text,
        accept=_ACCEPT_BY_FORMAT[format],
        body=_without_none({"url": url, "format": format, **options}),
    )


def convert_pdf(url: str, **options: Any) -> RequestSpec[PdfDocument]:
    return RequestSpec(
        "POST",
        "/api/v1/convert",
        _parse_pdf,
        accept=_ACCEPT_BY_FORMAT["pdf"],
        body=_without_none({"url": url, "format": "pdf", **options}),
    )


def replies(url: str, max: Optional[int]) -> RequestSpec[RepliesResult]:
    return RequestSpec(
        "GET",
        "/api/v1/replies",
        _json_parser(RepliesResult.from_dict),
        params=_query({"url": url, "max": max}),
    )


def credits() -> RequestSpec[CreditBalance]:
    return RequestSpec("GET", "/api/v1/credits", _json_parser(CreditBalance.from_dict))


SwapResult = Union[TextDocument, ConvertResult, PdfDocument]


def _handle_segment(handle: str) -> str:
    name = handle[1:] if handle.startswith("@") else handle
    if not _HANDLE.fullmatch(name):
        raise ValueError(f"Not an X username: {handle!r}")
    return name


def _swap(path: str, format: str, options: Mapping[str, Any]) -> RequestSpec[SwapResult]:
    if format not in _ACCEPT_BY_FORMAT:
        raise ValueError(f"Unknown format: {format!r}")
    parse: Callable[[httpx.Response], SwapResult]
    if format == "json":
        parse = _json_parser(ConvertResult.from_dict)
    elif format == "pdf":
        parse = _parse_pdf
    else:
        parse = _parse_text
    return RequestSpec(
        "GET",
        path,
        parse,
        accept=_ACCEPT_BY_FORMAT[format],
        params=_query({"format": format, **options}),
    )


def swap_profile(handle: str, format: str, **options: Any) -> RequestSpec[SwapResult]:
    return _swap(f"/api/v1/swap/{_handle_segment(handle)}", format, options)


def swap_post(handle: str, post_id: str, format: str, **options: Any) -> RequestSpec[SwapResult]:
    if not _POST_ID.fullmatch(post_id):
        raise ValueError(f"Not a post id: {post_id!r}")
    return _swap(f"/api/v1/swap/{_handle_segment(handle)}/status/{post_id}", format, options)
