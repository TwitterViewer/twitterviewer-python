"""Response models.

Every model is a frozen dataclass. Unknown fields sent by the server are ignored, so new
fields in the API do not break older versions of the SDK.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Optional, Union

Json = Mapping[str, Any]


def _datetime(value: str) -> datetime:
    # datetime.fromisoformat() accepts a trailing "Z" only from Python 3.11.
    if value.endswith("Z"):
        value = value[:-1] + "+00:00"
    return datetime.fromisoformat(value)


def _optional_datetime(value: Optional[str]) -> Optional[datetime]:
    return None if value is None else _datetime(value)


@dataclass(frozen=True)
class UserLite:
    """The author information attached to every post."""

    id: str
    handle: str
    """Username without ``@``."""
    name: str
    avatar_url: Optional[str]
    verified: bool
    verified_type: Optional[str]
    """``"blue"``, ``"business"``, ``"government"`` or ``None``."""
    protected: bool

    @classmethod
    def from_dict(cls, data: Json) -> UserLite:
        return cls(
            id=data["id"],
            handle=data["handle"],
            name=data["name"],
            avatar_url=data.get("avatarUrl"),
            verified=data["verified"],
            verified_type=data.get("verifiedType"),
            protected=data["protected"],
        )


@dataclass(frozen=True)
class User(UserLite):
    """A full profile."""

    banner_url: Optional[str]
    bio: str
    location: Optional[str]
    website: Optional[str]
    followers: Optional[int]
    following: Optional[int]
    posts_count: Optional[int]
    likes_count: Optional[int]
    media_count: Optional[int]
    created_at: Optional[datetime]
    pinned_tweet_ids: list[str]

    @classmethod
    def from_dict(cls, data: Json) -> User:
        return cls(
            **vars(UserLite.from_dict(data)),
            banner_url=data.get("bannerUrl"),
            bio=data["bio"],
            location=data.get("location"),
            website=data.get("website"),
            followers=data.get("followers"),
            following=data.get("following"),
            posts_count=data.get("postsCount"),
            likes_count=data.get("likesCount"),
            media_count=data.get("mediaCount"),
            created_at=_optional_datetime(data.get("createdAt")),
            pinned_tweet_ids=list(data["pinnedTweetIds"]),
        )


@dataclass(frozen=True)
class VideoVariant:
    url: str
    content_type: str
    bitrate: Optional[float]
    width: Optional[int]
    height: Optional[int]

    @classmethod
    def from_dict(cls, data: Json) -> VideoVariant:
        return cls(
            url=data["url"],
            content_type=data["contentType"],
            bitrate=data.get("bitrate"),
            width=data.get("width"),
            height=data.get("height"),
        )


@dataclass(frozen=True)
class Media:
    id: str
    kind: str
    """``"photo"``, ``"video"`` or ``"gif"``."""
    url: str
    """Photo address; cover image for video and GIF."""
    width: Optional[int]
    height: Optional[int]
    alt_text: Optional[str]
    duration_ms: Optional[float]
    variants: list[VideoVariant]

    @classmethod
    def from_dict(cls, data: Json) -> Media:
        return cls(
            id=data["id"],
            kind=data["kind"],
            url=data["url"],
            width=data.get("width"),
            height=data.get("height"),
            alt_text=data.get("altText"),
            duration_ms=data.get("durationMs"),
            variants=[VideoVariant.from_dict(v) for v in data["variants"]],
        )


@dataclass(frozen=True)
class Article:
    id: str
    title: str
    markdown: str
    """Article body as Markdown; preview text when the body is not available."""
    cover_url: Optional[str]
    url: str

    @classmethod
    def from_dict(cls, data: Json) -> Article:
        return cls(
            id=data["id"],
            title=data["title"],
            markdown=data["markdown"],
            cover_url=data.get("coverUrl"),
            url=data["url"],
        )


@dataclass(frozen=True)
class PollOption:
    label: str
    votes: Optional[int]

    @classmethod
    def from_dict(cls, data: Json) -> PollOption:
        return cls(label=data["label"], votes=data.get("votes"))


@dataclass(frozen=True)
class Poll:
    options: list[PollOption]
    total_votes: Optional[int]
    ends_at: Optional[datetime]
    ended: bool

    @classmethod
    def from_dict(cls, data: Json) -> Poll:
        return cls(
            options=[PollOption.from_dict(o) for o in data["options"]],
            total_votes=data.get("totalVotes"),
            ends_at=_optional_datetime(data.get("endsAt")),
            ended=data["ended"],
        )


@dataclass(frozen=True)
class Card:
    """A link preview."""

    url: str
    title: Optional[str]
    description: Optional[str]
    domain: Optional[str]
    image_url: Optional[str]

    @classmethod
    def from_dict(cls, data: Json) -> Card:
        return cls(
            url=data["url"],
            title=data.get("title"),
            description=data.get("description"),
            domain=data.get("domain"),
            image_url=data.get("imageUrl"),
        )


@dataclass(frozen=True)
class ReplyTarget:
    tweet_id: str
    handle: str

    @classmethod
    def from_dict(cls, data: Json) -> ReplyTarget:
        return cls(tweet_id=data["tweetId"], handle=data["handle"])


@dataclass(frozen=True)
class Tweet:
    """A post. Counts are ``None`` when X does not report them."""

    id: str
    url: str
    author: UserLite
    text: str
    lang: Optional[str]
    created_at: datetime
    reply_count: Optional[int]
    repost_count: Optional[int]
    like_count: Optional[int]
    quote_count: Optional[int]
    bookmark_count: Optional[int]
    view_count: Optional[int]
    media: list[Media]
    quoted: Optional[Tweet]
    reposted_by: Optional[UserLite]
    in_reply_to: Optional[ReplyTarget]
    conversation_id: Optional[str]
    pinned: bool
    article: Optional[Article] = None
    poll: Optional[Poll] = None
    card: Optional[Card] = None
    community_note: Optional[str] = None
    sensitive: bool = False

    @classmethod
    def from_dict(cls, data: Json) -> Tweet:
        quoted = data.get("quoted")
        reposted_by = data.get("repostedBy")
        in_reply_to = data.get("inReplyTo")
        article = data.get("article")
        poll = data.get("poll")
        card = data.get("card")
        return cls(
            id=data["id"],
            url=data["url"],
            author=UserLite.from_dict(data["author"]),
            text=data["text"],
            lang=data.get("lang"),
            created_at=_datetime(data["createdAt"]),
            reply_count=data.get("replyCount"),
            repost_count=data.get("repostCount"),
            like_count=data.get("likeCount"),
            quote_count=data.get("quoteCount"),
            bookmark_count=data.get("bookmarkCount"),
            view_count=data.get("viewCount"),
            media=[Media.from_dict(m) for m in data["media"]],
            quoted=Tweet.from_dict(quoted) if quoted else None,
            reposted_by=UserLite.from_dict(reposted_by) if reposted_by else None,
            in_reply_to=ReplyTarget.from_dict(in_reply_to) if in_reply_to else None,
            conversation_id=data.get("conversationId"),
            pinned=data["pinned"],
            article=Article.from_dict(article) if article else None,
            poll=Poll.from_dict(poll) if poll else None,
            card=Card.from_dict(card) if card else None,
            community_note=data.get("communityNote"),
            sensitive=bool(data.get("sensitive", False)),
        )


@dataclass(frozen=True)
class Credits:
    """What a call cost. 1 credit is 1 post returned."""

    charged: int
    remaining: int

    @classmethod
    def from_dict(cls, data: Json) -> Credits:
        return cls(charged=data["charged"], remaining=data["remaining"])


@dataclass(frozen=True)
class ConvertResult:
    kind: str
    """``"post"``, ``"thread"``, ``"conversation"`` or ``"profile"``."""
    title: str
    source_url: str
    author: Union[User, UserLite]
    """A :class:`User` when the full profile is available, otherwise a :class:`UserLite`."""
    markdown: str
    """The document as Markdown, or Obsidian Markdown with ``format="obsidian"``."""
    text: str
    posts: list[Tweet]
    replies: list[Tweet]
    """Filled only with ``scope="conversation"``."""
    posts_returned: int
    """Posts, replies and quoted posts: the credit cost of a first request."""
    word_count: int
    credits: Credits
    rate_limit_remaining: Optional[int] = None

    @classmethod
    def from_dict(cls, data: Json, rate_limit_remaining: Optional[int] = None) -> ConvertResult:
        author = data["author"]
        return cls(
            kind=data["kind"],
            title=data["title"],
            source_url=data["sourceUrl"],
            author=(User if "pinnedTweetIds" in author else UserLite).from_dict(author),
            markdown=data["markdown"],
            text=data["text"],
            posts=[Tweet.from_dict(t) for t in data["posts"]],
            replies=[Tweet.from_dict(t) for t in data["replies"]],
            posts_returned=data["postsReturned"],
            word_count=data["wordCount"],
            credits=Credits.from_dict(data["credits"]),
            rate_limit_remaining=rate_limit_remaining,
        )


@dataclass(frozen=True)
class RepliesResult:
    source_url: str
    replies: list[Tweet]
    posts_returned: int
    """``len(replies)``. Quoted posts are not counted here but are charged."""
    credits: Credits
    rate_limit_remaining: Optional[int] = None

    @classmethod
    def from_dict(cls, data: Json, rate_limit_remaining: Optional[int] = None) -> RepliesResult:
        return cls(
            source_url=data["sourceUrl"],
            replies=[Tweet.from_dict(t) for t in data["replies"]],
            posts_returned=data["postsReturned"],
            credits=Credits.from_dict(data["credits"]),
            rate_limit_remaining=rate_limit_remaining,
        )


@dataclass(frozen=True)
class PlanCredits:
    """Monthly subscription credits."""

    remaining: int
    granted: int
    expires_at: Optional[datetime]

    @classmethod
    def from_dict(cls, data: Json) -> PlanCredits:
        return cls(
            remaining=data["remaining"],
            granted=data["granted"],
            expires_at=_optional_datetime(data.get("expiresAt")),
        )


@dataclass(frozen=True)
class PurchasedCredits:
    """Credits that never expire, including the sign-up credits."""

    remaining: int

    @classmethod
    def from_dict(cls, data: Json) -> PurchasedCredits:
        return cls(remaining=data["remaining"])


@dataclass(frozen=True)
class CreditBalance:
    total: int
    unlimited: bool
    plan: PlanCredits
    purchased: PurchasedCredits
    rate_limit_remaining: Optional[int] = None

    @classmethod
    def from_dict(cls, data: Json, rate_limit_remaining: Optional[int] = None) -> CreditBalance:
        return cls(
            total=data["total"],
            unlimited=data["unlimited"],
            plan=PlanCredits.from_dict(data["plan"]),
            purchased=PurchasedCredits.from_dict(data["purchased"]),
            rate_limit_remaining=rate_limit_remaining,
        )


@dataclass(frozen=True)
class TextDocument:
    """A Markdown, Obsidian or plain text body."""

    content: str
    content_type: str
    posts_returned: Optional[int] = None
    """Posts in the document, quoted posts included."""
    credits: Optional[Credits] = None
    rate_limit_remaining: Optional[int] = None

    def __str__(self) -> str:
        return self.content


@dataclass(frozen=True)
class PdfDocument:
    content: bytes
    filename: Optional[str] = None
    """File name suggested by the server."""
    credits: Optional[Credits] = None
    rate_limit_remaining: Optional[int] = None

    def save(self, path: Union[str, os.PathLike[str]]) -> Path:
        """Write the PDF to ``path`` and return it."""
        target = Path(path)
        target.write_bytes(self.content)
        return target
