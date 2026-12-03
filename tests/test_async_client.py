from __future__ import annotations

import inspect
from typing import Any

import httpx
import pytest
import respx

from twitterviewer import (
    APIError,
    APITimeoutError,
    AsyncTwitterViewer,
    ConvertResult,
    PdfDocument,
    TextDocument,
    TwitterViewer,
)

pytestmark = pytest.mark.anyio

BASE = "https://twitterviewer.ai"
POST_URL = "https://x.com/NASA/status/100"
BALANCE = {
    "total": 1,
    "unlimited": False,
    "plan": {"remaining": 0, "granted": 0, "expiresAt": None},
    "purchased": {"remaining": 1},
}


def text_response() -> httpx.Response:
    return httpx.Response(200, content=b"# Hi", headers={"content-type": "text/markdown"})


def pdf_response() -> httpx.Response:
    return httpx.Response(200, content=b"%PDF", headers={"content-type": "application/pdf"})


@respx.mock
async def test_every_method(convert_body: dict[str, Any], tweet: dict[str, Any]) -> None:
    page = {"postsReturned": 1, "credits": {"charged": 1, "remaining": 1}}
    respx.post(f"{BASE}/api/v1/convert").mock(
        side_effect=[httpx.Response(200, json=convert_body), text_response(), pdf_response()]
    )
    respx.get(f"{BASE}/api/v1/convert").respond(json=convert_body)
    respx.get(f"{BASE}/api/v1/replies").respond(
        json={"sourceUrl": POST_URL, "replies": [tweet], **page}
    )
    respx.get(f"{BASE}/api/v1/credits").respond(json=BALANCE)
    respx.get(f"{BASE}/api/v1/swap/NASA").mock(return_value=text_response())
    respx.get(f"{BASE}/api/v1/swap/NASA/status/100").respond(json=convert_body)

    async with AsyncTwitterViewer("tv_live_test") as tv:
        assert isinstance(await tv.convert(POST_URL), ConvertResult)
        assert isinstance(await tv.convert_text(POST_URL), TextDocument)
        assert isinstance(await tv.convert_pdf(POST_URL), PdfDocument)
        assert (await tv.convert_by_query("@NASA")).kind == "thread"
        assert (await tv.replies(POST_URL)).source_url == POST_URL
        assert (await tv.credits()).total == 1
        assert (await tv.swap_profile("NASA")).content == "# Hi"
        assert (await tv.swap_post("NASA", "100", format="json")).kind == "thread"


@respx.mock
async def test_retries(sleeps: list[float]) -> None:
    respx.get(f"{BASE}/api/v1/credits").mock(
        side_effect=[
            httpx.Response(
                429,
                json={"error": {"code": "RATE_LIMITED", "message": "m", "retryAfterSec": 2}},
            ),
            httpx.ConnectError("down"),
            httpx.Response(200, json=BALANCE),
        ]
    )
    async with AsyncTwitterViewer("tv_live_test") as tv:
        assert (await tv.credits()).total == 1
    assert sleeps[0] == 2.0 and len(sleeps) == 2


@respx.mock
async def test_errors(sleeps: list[float]) -> None:
    respx.get(f"{BASE}/api/v1/credits").respond(
        402, json={"error": {"code": "LIMIT_REACHED", "message": "m"}}
    )
    respx.get(f"{BASE}/api/v1/replies").mock(side_effect=httpx.ReadTimeout("slow"))
    async with AsyncTwitterViewer("tv_live_test") as tv:
        with pytest.raises(APIError):
            await tv.credits()
        assert sleeps == []
        with pytest.raises(APITimeoutError):
            await tv.replies(POST_URL)
    assert len(sleeps) == 2


async def test_custom_http_client_is_left_open() -> None:
    http = httpx.AsyncClient()
    async with AsyncTwitterViewer("tv_live_x", http_client=http):
        pass
    assert not http.is_closed
    await http.aclose()


def public_methods(cls: type) -> dict[str, Any]:
    return {
        name: inspect.signature(member).parameters
        for name, member in inspect.getmembers(cls, inspect.isfunction)
        if not name.startswith("_")
    }


def test_both_clients_expose_the_same_methods() -> None:
    sync = public_methods(TwitterViewer)
    async_ = public_methods(AsyncTwitterViewer)
    sync.pop("close")
    async_.pop("aclose")
    assert sync.keys() == async_.keys()
    for name in sync:
        assert str(sync[name]) == str(async_[name]), name
