# TwitterViewer Python SDK

Official Python client for the [TwitterViewer](https://twitterviewer.ai) API: read public X (Twitter) posts, threads, profiles and replies as structured data, Markdown, plain text or PDF.

**Just want to read X in a browser?** [twitterviewer.app](https://twitterviewer.app) is the TwitterViewer web app: paste a post link or @username to read public X posts, threads, replies and profiles, no X account needed. [twitterviewer.ai](https://twitterviewer.ai) is the developer API that this SDK calls.

TwitterViewer is an independent service, not the official X API. All X access is read-only.

## Install

```bash
pip install twitterviewer
```

Python 3.9 or newer. The only dependency is [httpx](https://www.python-httpx.org/).

## Quickstart

The API needs a [Plus](https://twitterviewer.ai/pricing) subscription. Create an API key on the [account page](https://twitterviewer.ai/account/api) and export it:

```bash
export TWITTERVIEWER_API_KEY=tv_live_...
```

```python
from twitterviewer import TwitterViewer

with TwitterViewer() as tv:
    thread = tv.convert("https://x.com/NASA/status/1234567890")
    print(thread.title)
    print(thread.markdown)
    print(f"{thread.credits.charged} credits used, {thread.credits.remaining} left")
```

With asyncio:

```python
import asyncio

from twitterviewer import AsyncTwitterViewer


async def main() -> None:
    async with AsyncTwitterViewer() as tv:
        profile = await tv.convert("@NASA", max=10)
        for post in profile.posts:
            print(post.created_at, post.url, post.text)


asyncio.run(main())
```

`AsyncTwitterViewer` has the same methods as `TwitterViewer`.

## Configuration

```python
tv = TwitterViewer(
    api_key="tv_live_...",  # default: TWITTERVIEWER_API_KEY
    base_url="https://twitterviewer.ai",  # default: TWITTERVIEWER_BASE_URL, then this
    timeout=90.0,  # seconds per attempt, None to disable
    max_retries=2,  # retries after the first attempt
)
```

Pass `http_client=httpx.Client(...)` (or `httpx.AsyncClient`) to use a proxy or a custom transport. You close a client you pass in.

## Methods

| Method | API operation |
| --- | --- |
| `convert()` | `POST /api/v1/convert` |
| `convert_by_query()` | `GET /api/v1/convert` |
| `convert_text()` | `POST /api/v1/convert`, document body |
| `convert_pdf()` | `POST /api/v1/convert`, PDF body |
| `replies()` | `GET /api/v1/replies` |
| `credits()` | `GET /api/v1/credits` |
| `swap_profile()` | `GET /api/v1/swap/{handle}` |
| `swap_post()` | `GET /api/v1/swap/{handle}/status/{id}` |

Responses are frozen dataclasses with snake_case attributes; timestamps are `datetime` objects. Every response also has `rate_limit_remaining`.

### convert

A post link returns the author's thread by default. A profile link or `@handle` returns recent posts.

```python
post = tv.convert("https://x.com/NASA/status/1234567890", scope="post")
conversation = tv.convert("https://x.com/NASA/status/1234567890", scope="conversation")
print(len(conversation.replies))

profile = tv.convert("@NASA", max=50, replies=True, reposts=False)
for tweet in profile.posts:
    print(tweet.like_count, tweet.text)

note = tv.convert("@NASA", format="obsidian", stats="off")
print(note.markdown)  # Obsidian Markdown
```

| Argument | Values | Applies to |
| --- | --- | --- |
| `scope` | `"thread"` (default), `"post"`, `"conversation"` | post links |
| `stats` | `"all"` (default), `"root"`, `"off"` | rendered documents |
| `max` | 1 to 200, default 20 | profile links |
| `replies`, `reposts` | `bool`, default `False` | profile links |

### convert_by_query

The same call sent as a `GET` request.

```python
result = tv.convert_by_query("@NASA", max=5)
```

### convert_text

Returns only the document.

```python
doc = tv.convert_text("https://x.com/NASA/status/1234567890", format="markdown")
print(doc.content, doc.posts_returned)

plain = tv.convert_text("@NASA", format="text")
```

### convert_pdf

A PDF rendered on the server.

```python
pdf = tv.convert_pdf("https://x.com/NASA/status/1234567890", paper="letter")
pdf.save(pdf.filename or "thread.pdf")
```

### replies

```python
result = tv.replies("https://x.com/NASA/status/1234567890", max=40)
for reply in result.replies:
    print(reply.author.handle, reply.text)
```

### credits

```python
balance = tv.credits()
print(balance.total, balance.plan.remaining, balance.plan.expires_at, balance.purchased.remaining)
if balance.unlimited:
    print("unlimited account")
```

### swap_profile and swap_post

The path form of `convert`: the same path as on x.com. Markdown is returned unless you ask for another `format`, and the return type follows it.

```python
markdown = tv.swap_profile("NASA", max=10)  # TextDocument
data = tv.swap_post("NASA", "1234567890", format="json")  # ConvertResult
pdf = tv.swap_post("NASA", "1234567890", format="pdf")  # PdfDocument
```

## Errors

```python
from twitterviewer import APIConnectionError, APIError, ErrorCode

try:
    tv.convert("https://x.com/NASA/status/1234567890")
except APIError as error:
    if error.code == ErrorCode.LIMIT_REACHED:
        print(error.details.get("reason"))  # PLUS_REQUIRED or INSUFFICIENT_CREDITS
    elif error.code == ErrorCode.RATE_LIMITED:
        print("retry in", error.retry_after_sec, "seconds")
    else:
        print(error.status, error.code, error.message)
except APIConnectionError as error:
    print("network problem:", error)
```

All exceptions derive from `TwitterViewerError`:

| Exception | Raised when |
| --- | --- |
| `APIError` | The server returned an error status. Has `status`, `code`, `message`, `retry_after_sec`, `details`. |
| `APIConnectionError` | No usable response. |
| `APITimeoutError` | A subclass of `APIConnectionError`: the timeout expired. |
| `InvalidResponseError` | A successful response could not be parsed. |

`ValueError` is raised before any request for arguments that cannot be sent, such as a malformed username in `swap_post`.

| `ErrorCode` | Status | Meaning |
| --- | --- | --- |
| `INVALID_INPUT` | 400 | Missing or invalid parameter, or not an X link. |
| `UNAUTHORIZED` | 401 | Missing or unknown API key. |
| `LIMIT_REACHED` | 402 | No Plus plan (`PLUS_REQUIRED`), or not enough credits (`INSUFFICIENT_CREDITS`). |
| `PROTECTED` | 403 | The X account is protected. |
| `NOT_FOUND` | 404 | The post or account does not exist. |
| `SUSPENDED` | 410 | The X account is suspended. |
| `RATE_LIMITED` | 429 | Too many requests. |
| `INTERNAL` | 500 | Unexpected server error. |
| `UNSUPPORTED` | 501 | No data source can serve the request right now. |
| `UPSTREAM` | 502 | The X data source or PDF rendering failed. |
| `SERVICE_UNAVAILABLE` | 503 | Part of the service is unavailable. |

`ErrorCode` also defines the remaining codes of the API specification.

## Retries

Every method follows the same rules. Up to `max_retries` retries (default 2):

- Connection failures, timeouts and dropped connections: exponential backoff with jitter.
- `429` and `5xx`, including gateway error pages without a JSON body and `503` with `details.reason = IN_PROGRESS`: waits `retry_after_sec` when sent, otherwise exponential backoff.
- `402`, other `4xx` and `501 UNSUPPORTED` are not retried.
- If the server asks to wait more than 120 seconds, the error is raised immediately.

Retrying does not charge twice: see [Credits and rate limits](#credits-and-rate-limits).

## Credits and rate limits

- **1 credit = 1 post returned.** A quoted post counts as one more post. Author profile data is free.
- **A repeated request by the same account within 10 minutes returns the first result and is not charged again**, so retries are safe. The same request means:
  - convert: the same link (case-insensitive) with the same `scope`, `max`, `replies` and `reposts`. Changing `format` or `stats` does not matter; PDF is tracked separately.
  - replies: the same post id and `max`.
- If the first result was partial (limited by the balance) and the account now has credits, the request is treated as new and charged.
- An identical request sent while the first is still running waits for its result. If it is still running after a minute, the server answers `503` (`IN_PROGRESS`) with a retry delay.
- Errors and empty results are free.
- Plus adds 3,000 credits a month.
- 30 requests a minute per account. Every authenticated request counts, including `credits()` and failed calls.

## Development

```bash
uv sync
uv run pytest
uv run ruff check . && uv run ruff format --check . && uv run mypy
uv build
```

Integration tests run only when both variables are set. They spend credits.

```bash
TWITTERVIEWER_BASE_URL=http://localhost:3400 TWITTERVIEWER_API_KEY=tv_live_... uv run pytest -m integration
```

## License

MIT
