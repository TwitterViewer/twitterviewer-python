"""Fail when the SDK and the API specification drift apart."""

from __future__ import annotations

import dataclasses
import json
import re
from pathlib import Path
from typing import Any, Callable

import httpx
import pytest
import respx

import twitterviewer
from twitterviewer import AsyncTwitterViewer, ErrorCode, TwitterViewer

ROOT = Path(__file__).resolve().parent.parent
SPEC: dict[str, Any] = json.loads((ROOT / "openapi.json").read_text("utf-8"))
POST_URL = "https://x.com/NASA/status/100"

# operationId -> a call of the method that implements it
OPERATIONS: dict[str, tuple[str, Callable[[TwitterViewer], object]]] = {
    "convert": ("convert", lambda tv: tv.convert(POST_URL)),
    "convertByQuery": ("convert_by_query", lambda tv: tv.convert_by_query(POST_URL)),
    "listReplies": ("replies", lambda tv: tv.replies(POST_URL)),
    "getCredits": ("credits", lambda tv: tv.credits()),
    "swapProfile": ("swap_profile", lambda tv: tv.swap_profile("NASA")),
    "swapPost": ("swap_post", lambda tv: tv.swap_post("NASA", "100")),
}


def spec_operations() -> dict[str, tuple[str, str, dict[str, Any]]]:
    return {
        operation["operationId"]: (method.upper(), path, operation)
        for path, item in SPEC["paths"].items()
        for method, operation in item.items()
        if "CLI login" not in operation.get("tags", [])
    }


def snake(name: str) -> str:
    return re.sub(r"(?<!^)(?=[A-Z])", "_", name).lower()


def test_copy_matches_the_source_specification() -> None:
    source = ROOT.parent / "openapi.json"
    if not source.exists():
        pytest.skip("../openapi.json is not available")
    assert json.loads(source.read_text("utf-8")) == SPEC


def test_every_operation_has_a_method() -> None:
    assert set(spec_operations()) == set(OPERATIONS)
    for method, _ in OPERATIONS.values():
        assert callable(getattr(TwitterViewer, method))
        assert callable(getattr(AsyncTwitterViewer, method))


@pytest.mark.parametrize("operation_id", sorted(OPERATIONS))
def test_method_calls_the_documented_endpoint(operation_id: str) -> None:
    method, path, _ = spec_operations()[operation_id]
    expected = path.replace("{handle}", "NASA").replace("{id}", "100")
    with respx.mock:
        route = respx.route().mock(return_value=httpx.Response(401))
        with TwitterViewer("tv_live_test") as tv, pytest.raises(twitterviewer.APIError):
            OPERATIONS[operation_id][1](tv)
        request = route.calls.last.request
    assert (request.method, request.url.path) == (method, expected)


@pytest.mark.parametrize("operation_id", sorted(OPERATIONS))
def test_method_accepts_every_documented_parameter(operation_id: str) -> None:
    import inspect

    operation = spec_operations()[operation_id][2]
    names = {p["name"] for p in operation.get("parameters", [])}
    if "requestBody" in operation:
        ref = operation["requestBody"]["content"]["application/json"]["schema"]["$ref"]
        names |= set(SPEC["components"]["schemas"][ref.rsplit("/", 1)[1]]["properties"])
    # "thread=off" duplicates scope="post"; "paper" belongs to convert_pdf().
    names -= {"thread"}
    if operation_id in ("convert", "convertByQuery"):
        names -= {"paper"}
        assert "paper" in inspect.signature(TwitterViewer.convert_pdf).parameters
    aliases = {"id": "post_id"}
    accepted = set(
        inspect.signature(getattr(TwitterViewer, OPERATIONS[operation_id][0])).parameters
    )
    assert {aliases.get(n, n) for n in names} <= accepted


def test_error_codes_match() -> None:
    constants = {v for k, v in vars(ErrorCode).items() if k.isupper()}
    assert constants == set(SPEC["components"]["schemas"]["ErrorCode"]["enum"])


@pytest.mark.parametrize(
    ("schema", "model"),
    [
        (name, name)
        for name in (
            "UserLite",
            "User",
            "VideoVariant",
            "Media",
            "Article",
            "Poll",
            "Card",
            "Tweet",
            "ConvertResult",
            "RepliesResult",
            "CreditBalance",
        )
    ]
    + [("Billing", "Credits")],
)
def test_models_have_every_documented_field(schema: str, model: str) -> None:
    properties = SPEC["components"]["schemas"][schema]["properties"]
    fields = {f.name for f in dataclasses.fields(getattr(twitterviewer, model))}
    assert {snake(p) for p in properties} <= fields
