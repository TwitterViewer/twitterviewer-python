"""Calls a running server. Needs TWITTERVIEWER_BASE_URL and TWITTERVIEWER_API_KEY."""

from __future__ import annotations

from collections.abc import Iterator

import pytest

from twitterviewer import APIError, ConvertResult, ErrorCode, Tweet, TwitterViewer

from .conftest import REAL_ENV

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        not all(REAL_ENV.values()),
        reason="set TWITTERVIEWER_BASE_URL and TWITTERVIEWER_API_KEY",
    ),
]

HANDLE = "NASA"


@pytest.fixture(scope="module")
def tv() -> Iterator[TwitterViewer]:
    with TwitterViewer(
        REAL_ENV["TWITTERVIEWER_API_KEY"], base_url=REAL_ENV["TWITTERVIEWER_BASE_URL"]
    ) as client:
        yield client


@pytest.fixture(scope="module")
def post(tv: TwitterViewer) -> Tweet:
    profile = tv.swap_profile(HANDLE, format="json", max=3)
    assert isinstance(profile, ConvertResult) and profile.posts
    return profile.posts[0]


def test_credits(tv: TwitterViewer) -> None:
    assert tv.credits().total >= 0


def test_convert(tv: TwitterViewer, post: Tweet) -> None:
    result = tv.convert(post.url, scope="post")
    assert result.posts[0].id == post.id
    assert result.markdown
    assert tv.convert_by_query(post.url, scope="post").credits.charged == 0
    assert tv.convert_text(post.url, scope="post").content


def test_replies(tv: TwitterViewer, post: Tweet) -> None:
    assert tv.replies(post.url, max=2).posts_returned <= 2


def test_swap_post(tv: TwitterViewer, post: Tweet) -> None:
    assert tv.swap_post(post.author.handle, post.id, scope="post").content


def test_pdf(tv: TwitterViewer, post: Tweet) -> None:
    try:
        pdf = tv.convert_pdf(post.url, scope="post")
    except APIError as error:
        if error.code in (ErrorCode.LIMIT_REACHED, ErrorCode.SERVICE_UNAVAILABLE):
            pytest.skip(f"PDF not available for this account or server: {error}")
        raise
    assert pdf.content.startswith(b"%PDF")


def test_unknown_key() -> None:
    with (
        TwitterViewer("tv_live_invalid", base_url=REAL_ENV["TWITTERVIEWER_BASE_URL"]) as client,
        pytest.raises(APIError) as info,
    ):
        client.credits()
    assert info.value.code == ErrorCode.UNAUTHORIZED
