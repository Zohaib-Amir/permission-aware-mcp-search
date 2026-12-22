"""A deliberately naive version of server.py, kept only for comparison.

Do not use this. It makes three common mistakes, and the tests show each one
(run them with NAIVE=1):

- identity comes from a `user` tool argument, which the caller (or the model
  filling in the arguments) controls, and no user means no filtering;
- the access filter runs after top_k, so the page comes back short;
- get_document says "access denied" for documents that exist, which tells
  the caller the id is real.
"""

from typing import Annotated, Any

from fastmcp.exceptions import ToolError
from north_mcp_python_sdk import NorthMCPServer
from pydantic import Field

from . import corpus
from .server import NOT_FOUND, READ_ONLY


def build_server(trusted_issuers: list[str] | None = None) -> NorthMCPServer:
    mcp = NorthMCPServer(
        "permission-aware-search", trusted_issuers=trusted_issuers
    )

    @mcp.tool(annotations=READ_ONLY)
    def search_documents(
        query: str,
        top_k: Annotated[int, Field(ge=1, le=20)] = 5,
        user: str | None = None,
    ) -> list[dict[str, Any]]:
        """Search documents. Pass the user's email to filter by access."""
        hits = corpus.rank(query, corpus.DOCUMENTS)[:top_k]
        if user:
            hits = [d for d in hits if corpus.can_read(user, d)]
        return [corpus.as_result(d) for d in hits]

    @mcp.tool(annotations=READ_ONLY)
    def get_document(doc_id: str, user: str | None = None) -> dict[str, Any]:
        """Fetch one document by id."""
        doc = corpus.DOCUMENTS_BY_ID.get(doc_id)
        if doc is None:
            raise ToolError(NOT_FOUND)
        if user and not corpus.can_read(user, doc):
            raise ToolError("Access denied: you cannot read this document.")
        return corpus.as_result(doc)

    return mcp
