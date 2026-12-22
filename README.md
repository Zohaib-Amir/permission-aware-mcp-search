# permission-aware-mcp-search

An MCP server built on [north-mcp-python-sdk](https://github.com/cohere-ai/north-mcp-python-sdk/tree/0.4.7) (`NorthMCPServer`, tag 0.4.7) with two read-only tools, `search_documents(query, top_k)` and `get_document(doc_id)`. The server can read every document, so it filters by the caller's email from the ID token (`get_access_token().claims`), never from a tool argument. The documents and user directory in `data/` are made-up sample data.

[The SDK's test_north_mcp_server.py](https://github.com/cohere-ai/north-mcp-python-sdk/blob/0.4.7/tests/test_north_mcp_server.py) checks status codes (auth and /health); none of its tests calls a tool. These tests call the tools as Alice and Bob over streamable HTTP through `httpx.ASGITransport`, set up like the SDK's tests.

```
uv run pytest -q                            # 15 passed
NAIVE=1 uv run pytest -q                    # 4 failed, 11 passed
uv run python -m permission_aware_search    # serves http://127.0.0.1:5222/mcp
```

`NAIVE=1` swaps in `naive_server.py` (user as a tool argument, filtering after `top_k`). PowerShell: `$env:NAIVE=1`.

| Rule | Test |
|---|---|
| Same query, different users (Bearer and X-North-ID-Token) | `test_alice_and_bob_get_different_results` |
| `top_k` counts only readable documents | `test_top_k_counts_only_documents_the_user_can_read` |
| Restricted and missing ids look the same | `test_restricted_and_missing_ids_get_the_same_answer` |
| No identity from tool arguments | `test_spoofed_user_argument_is_not_accepted` |
| No email in the ID token: refuse | `test_no_verified_email_fails_closed` |
| Citations use [`_north_metadata`](https://github.com/cohere-ai/north-mcp-python-sdk/blob/0.4.7/examples/server_with_citations.py) | `test_results_carry_north_citation_metadata` |
| `trusted_issuers`: unsigned, wrongly signed or expired token gets 401 | `test_bad_token_gets_401` |

## Rough edges

- Most tests run in open-auth mode, where token signatures are not checked. Production needs `trusted_issuers`; `tests/test_auth.py` runs a local issuer to show it.
- When the ID token has no email claim, the SDK takes it from the `X-North-User-Email` header. This server refuses those requests.
- The SDK README shows the deprecated `get_authenticated_user`; this uses `get_access_token`, like the [SDK's examples](https://github.com/cohere-ai/north-mcp-python-sdk/blob/0.4.7/examples/server_with_auth.py).
- The SDK pins `fastmcp<3.4.3` ([#61](https://github.com/cohere-ai/north-mcp-python-sdk/issues/61)); results may change after [#65](https://github.com/cohere-ai/north-mcp-python-sdk/pull/65).
- Scoring is plain keyword counting. Next: groups from a real source's ACLs, and real North tokens.
