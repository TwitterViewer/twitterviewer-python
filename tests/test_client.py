from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

import httpx
import pytest
import respx

from twitterviewer import (
    ConvertResult,
    InvalidResponseError,
    PdfDocument,
    TextDocument,
    TwitterViewer,
    TwitterViewerError,
    User,
    UserLite,
    __version__,
)

BASE = "https://twitterviewer.ai"
POST_URL = "https://x.com/NASA/status/100"
HEADERS = {
    "x-credits-charged": "2",
    "x-credits-remaining": "48",
    "x-ratelimit-remaining": "9",
}


@pytest.fixture
def tv() -> Iterator[TwitterViewer]:
    with TwitterViewer("tv_live_test") as client:
        yield client


def markdown_response(content_type: str = "text/markdown; charset=utf-8") -> httpx.Response:
    return httpx.Response(
        200,
        content=b"# Hello",
        headers={**HEADERS, "content-type": content_type, "x-posts-returned": "2"},
    )


def pdf_response() -> httpx.Response:
    return httpx.Response(
        200,
        content=b"%PDF-1.7 \x00\xff",
        headers={
            **HEADERS,
            "content-type": "application/pdf",
            "content-disposition": 'inline; filename="Hello.pdf"',
        },
    )


@respx.mock
def test_convert(tv: TwitterViewer, convert_body: dict[str, Any]) -> None:
    route = respx.post(f"{BASE}/api/v1/convert").respond(json=convert_body, headers=HEADERS)

    result = tv.convert(POST_URL, scope="conversation", max=5, replies=False)

    request = route.calls.last.request
    assert json.loads(request.content) == {
        "url": POST_URL,
        "format": "json",
        "scope": "conversation",
        "max": 5,
        "replies": False,
    }
    assert request.headers["authorization"] == "Bearer tv_live_test"
    assert request.headers["accept"] == "application/json"
    assert request.headers["user-agent"] == f"twitterviewer-python/{__version__}"
    assert result.posts_returned == 2
    assert result.credits.charged == 2
    assert result.rate_limit_remaining == 9
    assert isinstance(result.author, User)
    assert result.author.followers == 10
    post = result.posts[0]
    assert post.created_at == datetime(2026, 11, 30, 12, 34, 56, 789000, tzinfo=timezone.utc)
    assert post.quoted is not None and post.quoted.id == "99"
    assert post.in_reply_to is not None and post.in_reply_to.tweet_id == "98"
    assert post.media[0].variants[0].content_type == "video/mp4"
    assert post.poll is not None and post.poll.options[0].votes == 5
    assert post.community_note == "note"
    assert post.sensitive


@respx.mock
def test_short_author_and_optional_fields(
    tv: TwitterViewer, convert_body: dict[str, Any], tweet: dict[str, Any]
) -> None:
    minimal = tweet["quoted"]
    convert_body.update(author=tweet["author"], posts=[minimal])
    respx.post(f"{BASE}/api/v1/convert").respond(json=convert_body)

    result = tv.convert(POST_URL)

    assert type(result.author) is UserLite
    assert result.posts[0].article is None
    assert result.posts[0].sensitive is False
    assert result.rate_limit_remaining is None


@respx.mock
def test_convert_by_query(tv: TwitterViewer, convert_body: dict[str, Any]) -> None:
    route = respx.get(f"{BASE}/api/v1/convert").respond(json=convert_body)

    tv.convert_by_query("@NASA", max=5, replies=True, reposts=False, format="obsidian")

    assert dict(route.calls.last.request.url.params) == {
        "url": "@NASA",
        "format": "obsidian",
        "max": "5",
        "replies": "true",
        "reposts": "false",
    }


@pytest.mark.parametrize(
    ("format", "accept"),
    [("markdown", "text/markdown"), ("obsidian", "text/markdown"), ("text", "text/plain")],
)
@respx.mock
def test_convert_text(tv: TwitterViewer, format: Any, accept: str) -> None:
    route = respx.post(f"{BASE}/api/v1/convert").mock(return_value=markdown_response())

    doc = tv.convert_text(POST_URL, format=format, stats="off")

    request = route.calls.last.request
    assert request.headers["accept"] == accept
    assert json.loads(request.content) == {"url": POST_URL, "format": format, "stats": "off"}
    assert str(doc) == "# Hello"
    assert doc.posts_returned == 2
    assert doc.credits is not None and doc.credits.remaining == 48


@respx.mock
def test_convert_pdf(tv: TwitterViewer, tmp_path: Path) -> None:
    route = respx.post(f"{BASE}/api/v1/convert").mock(return_value=pdf_response())

    pdf = tv.convert_pdf(POST_URL, paper="letter")

    assert json.loads(route.calls.last.request.content) == {
        "url": POST_URL,
        "format": "pdf",
        "paper": "letter",
    }
    assert pdf.filename == "Hello.pdf"
    assert pdf.credits is not None and pdf.credits.charged == 2
    assert pdf.save(tmp_path / "out.pdf").read_bytes() == b"%PDF-1.7 \x00\xff"


@pytest.mark.parametrize(
    ("disposition", "filename"),
    [
        (
            "inline; filename=\"thread.pdf\"; filename*=UTF-8''%E6%9D%B1%E4%BA%AC.pdf",
            "\u6771\u4eac.pdf",
        ),
        ('inline; filename="Hello.pdf"', "Hello.pdf"),
        ("inline", None),
    ],
)
@respx.mock
def test_pdf_filename(tv: TwitterViewer, disposition: str, filename: Optional[str]) -> None:
    respx.post(f"{BASE}/api/v1/convert").respond(
        content=b"%PDF",
        headers={"content-type": "application/pdf", "content-disposition": disposition},
    )
    assert tv.convert_pdf(POST_URL).filename == filename


@respx.mock
def test_replies(tv: TwitterViewer, tweet: dict[str, Any]) -> None:
    route = respx.get(f"{BASE}/api/v1/replies").respond(
        json={
            "sourceUrl": POST_URL,
            "replies": [tweet],
            "postsReturned": 1,
            "credits": {"charged": 2, "remaining": 1},
        }
    )

    result = tv.replies(POST_URL)

    assert dict(route.calls.last.request.url.params) == {"url": POST_URL}
    assert result.source_url == POST_URL
    assert len(result.replies) == 1


@respx.mock
def test_credits(tv: TwitterViewer) -> None:
    respx.get(f"{BASE}/api/v1/credits").respond(
        json={
            "total": 50,
            "unlimited": False,
            "plan": {"remaining": 0, "granted": 0, "expiresAt": None},
            "purchased": {"remaining": 50},
        },
        headers=HEADERS,
    )

    balance = tv.credits()

    assert balance.total == 50
    assert balance.plan.expires_at is None
    assert balance.purchased.remaining == 50
    assert balance.rate_limit_remaining == 9


@respx.mock
def test_swap_profile_defaults_to_markdown(tv: TwitterViewer) -> None:
    route = respx.get(f"{BASE}/api/v1/swap/NASA").mock(return_value=markdown_response())

    doc = tv.swap_profile("@NASA", max=3)

    request = route.calls.last.request
    assert dict(request.url.params) == {"format": "markdown", "max": "3"}
    assert request.headers["accept"] == "text/markdown"
    assert isinstance(doc, TextDocument)


@respx.mock
def test_swap_post_formats(tv: TwitterViewer, convert_body: dict[str, Any]) -> None:
    route = respx.get(f"{BASE}/api/v1/swap/NASA/status/100")
    route.side_effect = [
        httpx.Response(200, json=convert_body),
        pdf_response(),
        markdown_response("text/plain; charset=utf-8"),
    ]

    assert isinstance(tv.swap_post("NASA", "100", format="json"), ConvertResult)
    assert isinstance(tv.swap_post("NASA", "100", format="pdf", paper="a4"), PdfDocument)
    text = tv.swap_post("NASA", "100", format="text", scope="post")

    assert text.content == "# Hello"
    assert dict(route.calls.last.request.url.params) == {"format": "text", "scope": "post"}


@pytest.mark.parametrize(
    ("handle", "post_id"),
    [("../credits", "1"), ("", "1"), ("a" * 16, "1"), ("NASA", "1/2"), ("NASA", "abc")],
)
def test_swap_rejects_bad_path_values(tv: TwitterViewer, handle: str, post_id: str) -> None:
    with pytest.raises(ValueError):
        tv.swap_post(handle, post_id)


def test_pdf_has_its_own_method(tv: TwitterViewer) -> None:
    with pytest.raises(ValueError, match="convert_pdf"):
        tv.convert(POST_URL, format="pdf")  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        tv.convert_text(POST_URL, format="pdf")  # type: ignore[arg-type]


@respx.mock
@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(200, text="<html></html>", headers={"content-type": "text/html"}),
        httpx.Response(200, json={"unexpected": True}),
    ],
)
def test_unusable_success_response(tv: TwitterViewer, response: httpx.Response) -> None:
    respx.get(f"{BASE}/api/v1/credits").mock(return_value=response)
    with pytest.raises(InvalidResponseError):
        tv.credits()


@respx.mock
def test_html_is_not_returned_as_a_document(tv: TwitterViewer) -> None:
    respx.post(f"{BASE}/api/v1/convert").respond(200, html="<html></html>")
    with pytest.raises(InvalidResponseError):
        tv.convert_text(POST_URL)


def test_configuration_from_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TWITTERVIEWER_API_KEY", "tv_live_env")
    monkeypatch.setenv("TWITTERVIEWER_BASE_URL", "http://localhost:3400/")
    with respx.mock:
        route = respx.get("http://localhost:3400/api/v1/credits").respond(401)
        with TwitterViewer() as client, pytest.raises(TwitterViewerError):
            client.credits()
        assert route.calls.last.request.headers["authorization"] == "Bearer tv_live_env"


def test_arguments_override_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TWITTERVIEWER_BASE_URL", "http://localhost:3400")
    client = TwitterViewer("tv_live_x", base_url="https://example.com/", timeout=5, max_retries=-1)
    assert (client.base_url, client.timeout, client.max_retries) == ("https://example.com", 5, 0)


@respx.mock
def test_default_timeout_applies_to_requests() -> None:
    route = respx.get(f"{BASE}/api/v1/credits").respond(401)
    with TwitterViewer("tv_live_x") as client, pytest.raises(TwitterViewerError):
        client.credits()
    assert route.calls.last.request.extensions["timeout"]["read"] == 90.0


def test_missing_api_key() -> None:
    with pytest.raises(TwitterViewerError, match="TWITTERVIEWER_API_KEY"):
        TwitterViewer()


def test_custom_http_client_is_left_open() -> None:
    http = httpx.Client()
    with TwitterViewer("tv_live_x", http_client=http):
        pass
    assert not http.is_closed
    http.close()
