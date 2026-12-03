from __future__ import annotations

import asyncio
import os
import time
from collections.abc import Iterator
from typing import Any

import pytest

# The integration tests need the real values; every other test must not see them.
REAL_ENV = {
    name: os.environ.get(name) for name in ("TWITTERVIEWER_BASE_URL", "TWITTERVIEWER_API_KEY")
}


@pytest.fixture(autouse=True)
def isolated_env(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> None:
    if request.node.get_closest_marker("integration") is None:
        for name in REAL_ENV:
            monkeypatch.delenv(name, raising=False)
        # Requests are mocked; proxy settings of the machine must not change client setup.
        for name in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "NO_PROXY"):
            monkeypatch.delenv(name, raising=False)
            monkeypatch.delenv(name.lower(), raising=False)


@pytest.fixture
def sleeps(monkeypatch: pytest.MonkeyPatch) -> Iterator[list[float]]:
    """Record retry delays instead of sleeping."""
    recorded: list[float] = []

    async def fake_async_sleep(seconds: float) -> None:
        recorded.append(seconds)

    monkeypatch.setattr(time, "sleep", recorded.append)
    monkeypatch.setattr(asyncio, "sleep", fake_async_sleep)
    yield recorded


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def tweet() -> dict[str, Any]:
    author = {
        "id": "11348282",
        "handle": "NASA",
        "name": "NASA",
        "avatarUrl": None,
        "verified": True,
        "verifiedType": "government",
        "protected": False,
    }
    base: dict[str, Any] = {
        "id": "100",
        "url": "https://x.com/NASA/status/100",
        "author": author,
        "text": "Hello",
        "lang": "en",
        "createdAt": "2026-11-30T12:34:56.789Z",
        "replyCount": 1,
        "repostCount": 2,
        "likeCount": 3,
        "quoteCount": None,
        "bookmarkCount": None,
        "viewCount": 4,
        "media": [],
        "quoted": None,
        "repostedBy": None,
        "inReplyTo": None,
        "conversationId": "100",
        "pinned": False,
    }
    quoted = {**base, "id": "99"}
    return {
        **base,
        "quoted": quoted,
        "repostedBy": author,
        "inReplyTo": {"tweetId": "98", "handle": "NASA"},
        "media": [
            {
                "id": "m1",
                "kind": "video",
                "url": "https://pbs.twimg.com/x.jpg",
                "width": 640,
                "height": 360,
                "altText": None,
                "durationMs": 1000,
                "variants": [
                    {
                        "url": "https://video.twimg.com/x.mp4",
                        "contentType": "video/mp4",
                        "bitrate": 832000,
                        "width": None,
                        "height": None,
                    }
                ],
            }
        ],
        "article": {"id": "a", "title": "T", "markdown": "# T", "coverUrl": None, "url": "u"},
        "poll": {
            "options": [{"label": "Yes", "votes": 5}],
            "totalVotes": 5,
            "endsAt": "2026-12-01T00:00:00.000Z",
            "ended": False,
        },
        "card": {"url": "u", "title": None, "description": None, "domain": "d", "imageUrl": None},
        "communityNote": "note",
        "sensitive": True,
        "someFutureField": 1,
    }


@pytest.fixture
def convert_body(tweet: dict[str, Any]) -> dict[str, Any]:
    return {
        "kind": "thread",
        "title": "Hello",
        "sourceUrl": "https://x.com/NASA/status/100",
        "author": {
            **tweet["author"],
            "bannerUrl": None,
            "bio": "Space",
            "location": None,
            "website": None,
            "followers": 10,
            "following": 1,
            "postsCount": 5,
            "likesCount": None,
            "mediaCount": None,
            "createdAt": "2007-12-19T20:20:32.000Z",
            "pinnedTweetIds": [],
        },
        "markdown": "# Hello",
        "text": "Hello",
        "posts": [tweet],
        "replies": [],
        "postsReturned": 2,
        "wordCount": 1,
        "credits": {"charged": 2, "remaining": 48},
    }


__all__ = ["REAL_ENV"]
