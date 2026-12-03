from __future__ import annotations

from typing import Any, Optional

import httpx
import pytest
import respx

from twitterviewer import (
    APIConnectionError,
    APIError,
    APITimeoutError,
    ErrorCode,
    TwitterViewer,
)

BASE = "https://twitterviewer.ai"
BALANCE = {
    "total": 1,
    "unlimited": False,
    "plan": {"remaining": 0, "granted": 0, "expiresAt": None},
    "purchased": {"remaining": 1},
}
POST_URL = "https://x.com/NASA/status/1"
REPLIES = {
    "sourceUrl": POST_URL,
    "replies": [],
    "postsReturned": 0,
    "credits": {"charged": 0, "remaining": 1},
}


def failure(
    status: int, code: str, headers: Optional[dict[str, str]] = None, **extra: Any
) -> httpx.Response:
    return httpx.Response(
        status, json={"error": {"code": code, "message": "nope", **extra}}, headers=headers
    )


def client(**kwargs: Any) -> TwitterViewer:
    return TwitterViewer("tv_live_test", **kwargs)


@respx.mock
def test_429_waits_for_retry_after_sec(sleeps: list[float]) -> None:
    route = respx.get(f"{BASE}/api/v1/replies")
    route.side_effect = [
        failure(429, "RATE_LIMITED", retryAfterSec=7),
        httpx.Response(200, json=REPLIES),
    ]
    client().replies(POST_URL)
    assert sleeps == [7.0]
    assert route.call_count == 2


@respx.mock
def test_429_falls_back_to_the_header(sleeps: list[float]) -> None:
    respx.get(f"{BASE}/api/v1/credits").mock(
        side_effect=[
            failure(429, "RATE_LIMITED", headers={"retry-after": "3"}),
            httpx.Response(200, json=BALANCE),
        ]
    )
    client().credits()
    assert sleeps == [3.0]


@respx.mock
def test_long_retry_after_is_raised(sleeps: list[float]) -> None:
    route = respx.get(f"{BASE}/api/v1/credits").mock(
        return_value=failure(429, "RATE_LIMITED", retryAfterSec=3600)
    )
    with pytest.raises(APIError) as info:
        client().credits()
    assert info.value.retry_after_sec == 3600
    assert (route.call_count, sleeps) == (1, [])


@pytest.mark.parametrize("status", [500, 502, 503])
@respx.mock
def test_server_errors_back_off_then_raise(sleeps: list[float], status: int) -> None:
    route = respx.get(f"{BASE}/api/v1/replies").mock(return_value=failure(status, "UPSTREAM"))
    with pytest.raises(APIError) as info:
        client(max_retries=3).replies(POST_URL)
    assert info.value.status == status
    assert route.call_count == 4
    for delay, ceiling in zip(sleeps, (0.5, 1.0, 2.0)):
        assert ceiling * 0.75 <= delay <= ceiling


@respx.mock
def test_server_error_honours_retry_after_sec(sleeps: list[float]) -> None:
    respx.get(f"{BASE}/api/v1/credits").mock(
        side_effect=[
            failure(502, "UPSTREAM", retryAfterSec=30),
            httpx.Response(200, json=BALANCE),
        ]
    )
    client().credits()
    assert sleeps == [30.0]


@pytest.mark.parametrize(
    ("status", "code"),
    [
        (400, "INVALID_INPUT"),
        (401, "UNAUTHORIZED"),
        (402, "LIMIT_REACHED"),
        (403, "PROTECTED"),
        (404, "NOT_FOUND"),
        (410, "SUSPENDED"),
        (501, "UNSUPPORTED"),
    ],
)
@respx.mock
def test_not_retried(sleeps: list[float], status: int, code: str) -> None:
    route = respx.get(f"{BASE}/api/v1/credits").mock(return_value=failure(status, code))
    with pytest.raises(APIError) as info:
        client().credits()
    assert (info.value.status, info.value.code) == (status, code)
    assert (route.call_count, sleeps) == (1, [])


@respx.mock
def test_error_fields() -> None:
    details = {"reason": "INSUFFICIENT_CREDITS", "required": 3, "balance": 0}
    respx.get(f"{BASE}/api/v1/credits").mock(
        return_value=failure(402, "LIMIT_REACHED", details=details)
    )
    with pytest.raises(APIError) as info:
        client().credits()
    error = info.value
    assert error.code == ErrorCode.LIMIT_REACHED
    assert error.message == "nope"
    assert error.retry_after_sec is None
    assert error.details == details
    assert str(error) == "402 LIMIT_REACHED: nope"


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(504, text="<html>timeout</html>"),
        httpx.Response(504, json=["unexpected"]),
        httpx.Response(504, json={"error": "text"}),
    ],
)
@respx.mock
def test_gateway_error_page(sleeps: list[float], response: httpx.Response) -> None:
    credits_route = respx.get(f"{BASE}/api/v1/credits").mock(return_value=response)
    replies_route = respx.get(f"{BASE}/api/v1/replies").mock(return_value=response)

    with pytest.raises(APIError) as info:
        client().credits()
    assert (info.value.status, info.value.code) == (504, "")
    assert info.value.message.startswith("HTTP 504")
    assert credits_route.call_count == 3

    with pytest.raises(APIError):
        client().replies(POST_URL)
    assert replies_route.call_count == 3


@pytest.mark.parametrize("error", [httpx.ConnectError, httpx.ConnectTimeout])
@respx.mock
def test_connection_failures_are_always_retried(sleeps: list[float], error: Any) -> None:
    route = respx.get(f"{BASE}/api/v1/replies")
    route.side_effect = [error("down"), httpx.Response(200, json=REPLIES)]
    client().replies(POST_URL)
    assert route.call_count == 2
    assert len(sleeps) == 1


@pytest.mark.parametrize("error", [httpx.ReadTimeout, httpx.ReadError, httpx.RemoteProtocolError])
@pytest.mark.parametrize("method", ["convert", "replies"])
@respx.mock
def test_timeouts_and_drops_are_retried(sleeps: list[float], method: str, error: Any) -> None:
    route = respx.route().mock(side_effect=error("lost"))
    with pytest.raises(APIConnectionError) as info:
        getattr(client(), method)(POST_URL)
    assert isinstance(info.value, APITimeoutError) is (error is httpx.ReadTimeout)
    assert (route.call_count, len(sleeps)) == (3, 2)


@respx.mock
def test_in_progress_waits_then_returns_the_result(sleeps: list[float]) -> None:
    route = respx.get(f"{BASE}/api/v1/replies")
    route.side_effect = [
        failure(503, "SERVICE_UNAVAILABLE", retryAfterSec=5, details={"reason": "IN_PROGRESS"}),
        httpx.Response(200, json=REPLIES),
    ]
    assert client().replies(POST_URL).source_url == POST_URL
    assert (route.call_count, sleeps) == (2, [5.0])


@respx.mock
def test_connection_error_after_all_retries(sleeps: list[float]) -> None:
    route = respx.get(f"{BASE}/api/v1/credits").mock(side_effect=httpx.ConnectError("down"))
    with pytest.raises(APIConnectionError) as info:
        client().credits()
    assert not isinstance(info.value, APITimeoutError)
    assert isinstance(info.value.__cause__, httpx.ConnectError)
    assert route.call_count == 3


@respx.mock
def test_zero_retries(sleeps: list[float]) -> None:
    route = respx.get(f"{BASE}/api/v1/credits").mock(return_value=failure(500, "INTERNAL"))
    with pytest.raises(APIError):
        client(max_retries=0).credits()
    assert route.call_count == 1
