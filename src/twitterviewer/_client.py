"""The synchronous and asynchronous clients."""

from __future__ import annotations

import asyncio
import time
from types import TracebackType
from typing import Literal, Optional, TypeVar, Union, overload

import httpx

from . import _base
from ._base import DEFAULT_MAX_RETRIES, DEFAULT_TIMEOUT, BaseClient, RequestSpec
from .params import JsonFormat, Paper, Scope, Stats, TextFormat
from .types import (
    ConvertResult,
    CreditBalance,
    PdfDocument,
    RepliesResult,
    TextDocument,
)

T = TypeVar("T")


class TwitterViewer(BaseClient):
    """Synchronous client for the TwitterViewer API.

    Args:
        api_key: Defaults to the ``TWITTERVIEWER_API_KEY`` environment variable.
        base_url: Defaults to ``TWITTERVIEWER_BASE_URL``, then ``https://twitterviewer.ai``.
        timeout: Seconds allowed for each attempt; ``None`` disables the timeout.
        max_retries: Retries after the first attempt.
        http_client: A preconfigured :class:`httpx.Client` (proxies, transports). You close it.
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        *,
        base_url: Optional[str] = None,
        timeout: Optional[float] = DEFAULT_TIMEOUT,
        max_retries: int = DEFAULT_MAX_RETRIES,
        http_client: Optional[httpx.Client] = None,
    ) -> None:
        super().__init__(api_key, base_url, timeout, max_retries)
        self._owns_http = http_client is None
        self._http = http_client or httpx.Client()

    def close(self) -> None:
        """Close the underlying connection pool."""
        if self._owns_http:
            self._http.close()

    def __enter__(self) -> TwitterViewer:
        return self

    def __exit__(
        self,
        exc_type: Optional[type[BaseException]],
        exc: Optional[BaseException],
        traceback: Optional[TracebackType],
    ) -> None:
        self.close()

    def _send(self, spec: RequestSpec[T]) -> T:
        attempt = 0
        while True:
            try:
                response = self._http.request(**self._request_kwargs(spec))
            except httpx.TransportError as exc:
                delay = self._delay_after_transport_error(attempt)
                if delay is None:
                    raise _base.connection_error(exc) from exc
            except httpx.HTTPError as exc:
                raise _base.connection_error(exc) from exc
            else:
                if response.is_success:
                    return spec.parse(response)
                error = _base.api_error(response)
                delay = self._delay_after_response(error, attempt)
                if delay is None:
                    raise error
            time.sleep(delay)
            attempt += 1

    def convert(
        self,
        url: str,
        *,
        scope: Optional[Scope] = None,
        format: Optional[JsonFormat] = None,
        stats: Optional[Stats] = None,
        max: Optional[int] = None,
        replies: Optional[bool] = None,
        reposts: Optional[bool] = None,
    ) -> ConvertResult:
        """Convert a post, thread or profile and return structured data (``POST /api/v1/convert``).

        ``url`` is an x.com or twitter.com post or profile link, or an ``@handle``.
        ``max``, ``replies`` and ``reposts`` apply to profile links only.
        ``format="obsidian"`` makes the ``markdown`` field Obsidian flavoured.
        """
        return self._send(
            _base.convert(
                url,
                format,
                scope=scope,
                stats=stats,
                max=max,
                replies=replies,
                reposts=reposts,
            )
        )

    def convert_by_query(
        self,
        url: str,
        *,
        scope: Optional[Scope] = None,
        format: Optional[JsonFormat] = None,
        stats: Optional[Stats] = None,
        max: Optional[int] = None,
        replies: Optional[bool] = None,
        reposts: Optional[bool] = None,
    ) -> ConvertResult:
        """Same as :meth:`convert`, sent as ``GET /api/v1/convert``."""
        return self._send(
            _base.convert_by_query(
                url,
                format,
                scope=scope,
                stats=stats,
                max=max,
                replies=replies,
                reposts=reposts,
            )
        )

    def convert_text(
        self,
        url: str,
        *,
        format: TextFormat = "markdown",
        scope: Optional[Scope] = None,
        stats: Optional[Stats] = None,
        max: Optional[int] = None,
        replies: Optional[bool] = None,
        reposts: Optional[bool] = None,
    ) -> TextDocument:
        """Convert a link and return only the Markdown, Obsidian or plain text document."""
        return self._send(
            _base.convert_text(
                url,
                format,
                scope=scope,
                stats=stats,
                max=max,
                replies=replies,
                reposts=reposts,
            )
        )

    def convert_pdf(
        self,
        url: str,
        *,
        scope: Optional[Scope] = None,
        stats: Optional[Stats] = None,
        max: Optional[int] = None,
        replies: Optional[bool] = None,
        reposts: Optional[bool] = None,
        paper: Optional[Paper] = None,
    ) -> PdfDocument:
        """Convert a link to a PDF file rendered by the server."""
        return self._send(
            _base.convert_pdf(
                url,
                scope=scope,
                stats=stats,
                max=max,
                replies=replies,
                reposts=reposts,
                paper=paper,
            )
        )

    @overload
    def swap_profile(
        self,
        handle: str,
        *,
        format: TextFormat = "markdown",
        scope: Optional[Scope] = None,
        stats: Optional[Stats] = None,
        max: Optional[int] = None,
        replies: Optional[bool] = None,
        reposts: Optional[bool] = None,
        paper: Optional[Paper] = None,
    ) -> TextDocument: ...

    @overload
    def swap_profile(
        self,
        handle: str,
        *,
        format: Literal["json"],
        scope: Optional[Scope] = None,
        stats: Optional[Stats] = None,
        max: Optional[int] = None,
        replies: Optional[bool] = None,
        reposts: Optional[bool] = None,
        paper: Optional[Paper] = None,
    ) -> ConvertResult: ...

    @overload
    def swap_profile(
        self,
        handle: str,
        *,
        format: Literal["pdf"],
        scope: Optional[Scope] = None,
        stats: Optional[Stats] = None,
        max: Optional[int] = None,
        replies: Optional[bool] = None,
        reposts: Optional[bool] = None,
        paper: Optional[Paper] = None,
    ) -> PdfDocument: ...

    def swap_profile(
        self,
        handle: str,
        *,
        format: str = "markdown",
        scope: Optional[Scope] = None,
        stats: Optional[Stats] = None,
        max: Optional[int] = None,
        replies: Optional[bool] = None,
        reposts: Optional[bool] = None,
        paper: Optional[Paper] = None,
    ) -> Union[TextDocument, ConvertResult, PdfDocument]:
        """Convert the recent posts of a profile by its X path.

        The return type follows ``format``: :class:`TextDocument` for ``"markdown"``
        (default), ``"obsidian"`` and ``"text"``, :class:`ConvertResult` for ``"json"``,
        :class:`PdfDocument` for ``"pdf"``.
        """
        return self._send(
            _base.swap_profile(
                handle,
                format,
                scope=scope,
                stats=stats,
                max=max,
                replies=replies,
                reposts=reposts,
                paper=paper,
            )
        )

    @overload
    def swap_post(
        self,
        handle: str,
        post_id: str,
        *,
        format: TextFormat = "markdown",
        scope: Optional[Scope] = None,
        stats: Optional[Stats] = None,
        max: Optional[int] = None,
        replies: Optional[bool] = None,
        reposts: Optional[bool] = None,
        paper: Optional[Paper] = None,
    ) -> TextDocument: ...

    @overload
    def swap_post(
        self,
        handle: str,
        post_id: str,
        *,
        format: Literal["json"],
        scope: Optional[Scope] = None,
        stats: Optional[Stats] = None,
        max: Optional[int] = None,
        replies: Optional[bool] = None,
        reposts: Optional[bool] = None,
        paper: Optional[Paper] = None,
    ) -> ConvertResult: ...

    @overload
    def swap_post(
        self,
        handle: str,
        post_id: str,
        *,
        format: Literal["pdf"],
        scope: Optional[Scope] = None,
        stats: Optional[Stats] = None,
        max: Optional[int] = None,
        replies: Optional[bool] = None,
        reposts: Optional[bool] = None,
        paper: Optional[Paper] = None,
    ) -> PdfDocument: ...

    def swap_post(
        self,
        handle: str,
        post_id: str,
        *,
        format: str = "markdown",
        scope: Optional[Scope] = None,
        stats: Optional[Stats] = None,
        max: Optional[int] = None,
        replies: Optional[bool] = None,
        reposts: Optional[bool] = None,
        paper: Optional[Paper] = None,
    ) -> Union[TextDocument, ConvertResult, PdfDocument]:
        """Convert one post (and by default its thread) by its X path.

        The return type follows ``format``: :class:`TextDocument` for ``"markdown"``
        (default), ``"obsidian"`` and ``"text"``, :class:`ConvertResult` for ``"json"``,
        :class:`PdfDocument` for ``"pdf"``.
        """
        return self._send(
            _base.swap_post(
                handle,
                post_id,
                format,
                scope=scope,
                stats=stats,
                max=max,
                replies=replies,
                reposts=reposts,
                paper=paper,
            )
        )

    def replies(
        self,
        url: str,
        *,
        max: Optional[int] = None,
    ) -> RepliesResult:
        """Read the replies under a post. ``max`` is 1 to 100 (default 20)."""
        return self._send(_base.replies(url, max))

    def credits(self) -> CreditBalance:
        """Return the credit balance. Costs no credits, but counts toward the rate limit."""
        return self._send(_base.credits())


class AsyncTwitterViewer(BaseClient):
    """Asynchronous (asyncio) client for the TwitterViewer API. Same methods as
    :class:`TwitterViewer`.

    Args:
        api_key: Defaults to the ``TWITTERVIEWER_API_KEY`` environment variable.
        base_url: Defaults to ``TWITTERVIEWER_BASE_URL``, then ``https://twitterviewer.ai``.
        timeout: Seconds allowed for each attempt; ``None`` disables the timeout.
        max_retries: Retries after the first attempt.
        http_client: A preconfigured :class:`httpx.AsyncClient` (proxies, transports). You close it.
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        *,
        base_url: Optional[str] = None,
        timeout: Optional[float] = DEFAULT_TIMEOUT,
        max_retries: int = DEFAULT_MAX_RETRIES,
        http_client: Optional[httpx.AsyncClient] = None,
    ) -> None:
        super().__init__(api_key, base_url, timeout, max_retries)
        self._owns_http = http_client is None
        self._http = http_client or httpx.AsyncClient()

    async def aclose(self) -> None:
        """Close the underlying connection pool."""
        if self._owns_http:
            await self._http.aclose()

    async def __aenter__(self) -> AsyncTwitterViewer:
        return self

    async def __aexit__(
        self,
        exc_type: Optional[type[BaseException]],
        exc: Optional[BaseException],
        traceback: Optional[TracebackType],
    ) -> None:
        await self.aclose()

    async def _send(self, spec: RequestSpec[T]) -> T:
        attempt = 0
        while True:
            try:
                response = await self._http.request(**self._request_kwargs(spec))
            except httpx.TransportError as exc:
                delay = self._delay_after_transport_error(attempt)
                if delay is None:
                    raise _base.connection_error(exc) from exc
            except httpx.HTTPError as exc:
                raise _base.connection_error(exc) from exc
            else:
                if response.is_success:
                    return spec.parse(response)
                error = _base.api_error(response)
                delay = self._delay_after_response(error, attempt)
                if delay is None:
                    raise error
            await asyncio.sleep(delay)
            attempt += 1

    async def convert(
        self,
        url: str,
        *,
        scope: Optional[Scope] = None,
        format: Optional[JsonFormat] = None,
        stats: Optional[Stats] = None,
        max: Optional[int] = None,
        replies: Optional[bool] = None,
        reposts: Optional[bool] = None,
    ) -> ConvertResult:
        """Convert a post, thread or profile and return structured data (``POST /api/v1/convert``).

        ``url`` is an x.com or twitter.com post or profile link, or an ``@handle``.
        ``max``, ``replies`` and ``reposts`` apply to profile links only.
        ``format="obsidian"`` makes the ``markdown`` field Obsidian flavoured.
        """
        return await self._send(
            _base.convert(
                url,
                format,
                scope=scope,
                stats=stats,
                max=max,
                replies=replies,
                reposts=reposts,
            )
        )

    async def convert_by_query(
        self,
        url: str,
        *,
        scope: Optional[Scope] = None,
        format: Optional[JsonFormat] = None,
        stats: Optional[Stats] = None,
        max: Optional[int] = None,
        replies: Optional[bool] = None,
        reposts: Optional[bool] = None,
    ) -> ConvertResult:
        """Same as :meth:`convert`, sent as ``GET /api/v1/convert``."""
        return await self._send(
            _base.convert_by_query(
                url,
                format,
                scope=scope,
                stats=stats,
                max=max,
                replies=replies,
                reposts=reposts,
            )
        )

    async def convert_text(
        self,
        url: str,
        *,
        format: TextFormat = "markdown",
        scope: Optional[Scope] = None,
        stats: Optional[Stats] = None,
        max: Optional[int] = None,
        replies: Optional[bool] = None,
        reposts: Optional[bool] = None,
    ) -> TextDocument:
        """Convert a link and return only the Markdown, Obsidian or plain text document."""
        return await self._send(
            _base.convert_text(
                url,
                format,
                scope=scope,
                stats=stats,
                max=max,
                replies=replies,
                reposts=reposts,
            )
        )

    async def convert_pdf(
        self,
        url: str,
        *,
        scope: Optional[Scope] = None,
        stats: Optional[Stats] = None,
        max: Optional[int] = None,
        replies: Optional[bool] = None,
        reposts: Optional[bool] = None,
        paper: Optional[Paper] = None,
    ) -> PdfDocument:
        """Convert a link to a PDF file rendered by the server."""
        return await self._send(
            _base.convert_pdf(
                url,
                scope=scope,
                stats=stats,
                max=max,
                replies=replies,
                reposts=reposts,
                paper=paper,
            )
        )

    @overload
    async def swap_profile(
        self,
        handle: str,
        *,
        format: TextFormat = "markdown",
        scope: Optional[Scope] = None,
        stats: Optional[Stats] = None,
        max: Optional[int] = None,
        replies: Optional[bool] = None,
        reposts: Optional[bool] = None,
        paper: Optional[Paper] = None,
    ) -> TextDocument: ...

    @overload
    async def swap_profile(
        self,
        handle: str,
        *,
        format: Literal["json"],
        scope: Optional[Scope] = None,
        stats: Optional[Stats] = None,
        max: Optional[int] = None,
        replies: Optional[bool] = None,
        reposts: Optional[bool] = None,
        paper: Optional[Paper] = None,
    ) -> ConvertResult: ...

    @overload
    async def swap_profile(
        self,
        handle: str,
        *,
        format: Literal["pdf"],
        scope: Optional[Scope] = None,
        stats: Optional[Stats] = None,
        max: Optional[int] = None,
        replies: Optional[bool] = None,
        reposts: Optional[bool] = None,
        paper: Optional[Paper] = None,
    ) -> PdfDocument: ...

    async def swap_profile(
        self,
        handle: str,
        *,
        format: str = "markdown",
        scope: Optional[Scope] = None,
        stats: Optional[Stats] = None,
        max: Optional[int] = None,
        replies: Optional[bool] = None,
        reposts: Optional[bool] = None,
        paper: Optional[Paper] = None,
    ) -> Union[TextDocument, ConvertResult, PdfDocument]:
        """Convert the recent posts of a profile by its X path.

        The return type follows ``format``: :class:`TextDocument` for ``"markdown"``
        (default), ``"obsidian"`` and ``"text"``, :class:`ConvertResult` for ``"json"``,
        :class:`PdfDocument` for ``"pdf"``.
        """
        return await self._send(
            _base.swap_profile(
                handle,
                format,
                scope=scope,
                stats=stats,
                max=max,
                replies=replies,
                reposts=reposts,
                paper=paper,
            )
        )

    @overload
    async def swap_post(
        self,
        handle: str,
        post_id: str,
        *,
        format: TextFormat = "markdown",
        scope: Optional[Scope] = None,
        stats: Optional[Stats] = None,
        max: Optional[int] = None,
        replies: Optional[bool] = None,
        reposts: Optional[bool] = None,
        paper: Optional[Paper] = None,
    ) -> TextDocument: ...

    @overload
    async def swap_post(
        self,
        handle: str,
        post_id: str,
        *,
        format: Literal["json"],
        scope: Optional[Scope] = None,
        stats: Optional[Stats] = None,
        max: Optional[int] = None,
        replies: Optional[bool] = None,
        reposts: Optional[bool] = None,
        paper: Optional[Paper] = None,
    ) -> ConvertResult: ...

    @overload
    async def swap_post(
        self,
        handle: str,
        post_id: str,
        *,
        format: Literal["pdf"],
        scope: Optional[Scope] = None,
        stats: Optional[Stats] = None,
        max: Optional[int] = None,
        replies: Optional[bool] = None,
        reposts: Optional[bool] = None,
        paper: Optional[Paper] = None,
    ) -> PdfDocument: ...

    async def swap_post(
        self,
        handle: str,
        post_id: str,
        *,
        format: str = "markdown",
        scope: Optional[Scope] = None,
        stats: Optional[Stats] = None,
        max: Optional[int] = None,
        replies: Optional[bool] = None,
        reposts: Optional[bool] = None,
        paper: Optional[Paper] = None,
    ) -> Union[TextDocument, ConvertResult, PdfDocument]:
        """Convert one post (and by default its thread) by its X path.

        The return type follows ``format``: :class:`TextDocument` for ``"markdown"``
        (default), ``"obsidian"`` and ``"text"``, :class:`ConvertResult` for ``"json"``,
        :class:`PdfDocument` for ``"pdf"``.
        """
        return await self._send(
            _base.swap_post(
                handle,
                post_id,
                format,
                scope=scope,
                stats=stats,
                max=max,
                replies=replies,
                reposts=reposts,
                paper=paper,
            )
        )

    async def replies(
        self,
        url: str,
        *,
        max: Optional[int] = None,
    ) -> RepliesResult:
        """Read the replies under a post. ``max`` is 1 to 100 (default 20)."""
        return await self._send(_base.replies(url, max))

    async def credits(self) -> CreditBalance:
        """Return the credit balance. Costs no credits, but counts toward the rate limit."""
        return await self._send(_base.credits())
