"""Access rules, checked by calling the tools over streamable HTTP.

Sample data (data/): Alice is in finance, Bob is in engineering, both are in
all-staff, and one finance document is also shared with Bob by name.
"""

import pytest
from mcp_http import id_token

from permission_aware_search import corpus
from permission_aware_search.server import NO_IDENTITY, NOT_FOUND

ALICE, BOB = "alice@example.com", "bob@example.com"
QUERY = "revenue forecast"


@pytest.mark.parametrize("style", ["bearer", "x-north-id-token"])
async def test_alice_and_bob_get_different_results(connect, style):
    alice = await connect(ALICE, style)
    bob = await connect(BOB, style)

    assert await alice.search_ids(QUERY) == ["fin-001", "fin-002", "all-001", "shr-001"]
    assert await bob.search_ids(QUERY) == ["eng-001", "all-001", "shr-001"]


async def test_top_k_counts_only_documents_the_user_can_read(connect):
    # For this query the two best matches overall are finance-only.
    best_two = corpus.rank(QUERY, corpus.DOCUMENTS)[:2]
    assert not any(corpus.can_read(BOB, doc) for doc in best_two)

    bob = await connect(BOB)
    assert await bob.search_ids(QUERY, top_k=2) == ["eng-001", "all-001"]


async def test_restricted_and_missing_ids_get_the_same_answer(connect):
    bob = await connect(BOB)
    restricted = await bob.call("get_document", doc_id="fin-001")
    missing = await bob.call("get_document", doc_id="fin-999")

    assert restricted == missing
    assert restricted["isError"]
    assert restricted["content"][0]["text"] == NOT_FOUND


async def test_spoofed_user_argument_is_not_accepted(connect):
    bob = await connect(BOB)

    # fastmcp rejects the unknown `user` argument, so nothing comes back.
    assert await bob.search_ids(QUERY, user=ALICE) == []
    assert (await bob.call("get_document", doc_id="fin-001", user=ALICE))["isError"]
    # And no tool has a parameter that could carry an identity.
    for tool in (await bob.rpc("tools/list", {}))["tools"]:
        assert not {"user", "email"} & set(tool["inputSchema"]["properties"])


async def test_no_verified_email_fails_closed(connect):
    no_credentials = await connect(None)
    # An ID token with no email claim, plus the header the SDK falls back to.
    email_header_only = await connect(
        None,
        headers={"X-North-ID-Token": id_token(None), "X-North-User-Email": ALICE},
    )
    for session in (no_credentials, email_header_only):
        assert await session.search_ids(QUERY) == []
        result = await session.call("get_document", doc_id="all-002")
        assert result["isError"]
        assert result["content"][0]["text"] == NO_IDENTITY


async def test_user_missing_from_directory_sees_nothing(connect):
    eve = await connect("eve@example.com")
    assert await eve.search_ids(QUERY) == []


async def test_get_document_returns_a_readable_document(connect):
    alice = await connect(ALICE)
    result = await alice.call("get_document", doc_id="fin-001")
    assert result["structuredContent"]["title"] == "Q3 revenue forecast"


async def test_results_carry_north_citation_metadata(connect):
    alice = await connect(ALICE)
    result = await alice.call("search_documents", query=QUERY, top_k=1)
    [doc] = result["structuredContent"]["result"]

    assert doc["_north_metadata"] == {
        "renderer": "document",
        "content": doc["text"],
        "title": "Q3 revenue forecast",
        "url": "https://example.com/#fin-001",
    }
    assert (doc["title"], doc["url"]) == ("Q3 revenue forecast", "https://example.com/#fin-001")


async def test_tools_are_marked_read_only(connect):
    alice = await connect(ALICE)
    tools = (await alice.rpc("tools/list", {}))["tools"]

    assert sorted(t["name"] for t in tools) == ["get_document", "search_documents"]
    assert all(t["annotations"]["readOnlyHint"] is True for t in tools)
