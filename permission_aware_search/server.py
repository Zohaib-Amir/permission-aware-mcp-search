"""Document search MCP server that only returns what the calling user may read.

The server reads every document with its own access (like a service
credential would). It enforces the caller's access itself, using only the
identity in the North ID token that NorthMCPServer has already parsed.
"""

from typing import Annotated, Any

import jwt
from fastmcp.exceptions import ToolError
from fastmcp.server.dependencies import get_access_token
from mcp.types import ToolAnnotations
from north_mcp_python_sdk import NorthMCPServer
from pydantic import Field

from . import corpus

NO_IDENTITY = "No verified user identity on this request."
NOT_FOUND = "Document not found."
READ_ONLY = ToolAnnotations(readOnlyHint=True)


def caller_email() -> str:
    """Return the email inside the caller's ID token, or refuse the call.

    The SDK puts the email in AccessToken.claims. When the ID token has no
    email claim, the SDK falls back to the X-North-User-Email header (or the
    Bearer payload's user_email field). That value is not part of the token,
    so it is not accepted here.
    """
    token = get_access_token()
    email = token.claims.get("email") if token else None
    if token is None or not token.token or not email:
        raise ToolError(NO_IDENTITY)
    # Signature checks are left to the SDK (with trusted_issuers set); this
    # only confirms the email came from the token rather than a header.
    in_token = jwt.decode(token.token, options={"verify_signature": False})
    if in_token.get("email") != email:
        raise ToolError(NO_IDENTITY)
    return email.lower()


def build_server(trusted_issuers: list[str] | None = None) -> NorthMCPServer:
    """Without trusted_issuers the SDK decodes tokens but does not check
    their signatures. Use trusted_issuers for anything beyond local testing.
    """
    mcp = NorthMCPServer(
        "permission-aware-search", trusted_issuers=trusted_issuers
    )

    @mcp.tool(annotations=READ_ONLY)
    def search_documents(
        query: str, top_k: Annotated[int, Field(ge=1, le=20)] = 5
    ) -> list[dict[str, Any]]:
        """Search the documents you can read. Returns up to top_k results, best match first."""
        email = caller_email()
        readable = [d for d in corpus.DOCUMENTS if corpus.can_read(email, d)]
        # Filter first, then cut to top_k, so restricted documents that rank
        # highly cannot take up places on the page.
        return [corpus.as_result(d) for d in corpus.rank(query, readable)[:top_k]]

    @mcp.tool(annotations=READ_ONLY)
    def get_document(doc_id: str) -> dict[str, Any]:
        """Fetch one document by id."""
        email = caller_email()
        doc = corpus.DOCUMENTS_BY_ID.get(doc_id)
        # Same answer for "does not exist" and "exists but not yours", so a
        # caller cannot probe which ids exist.
        if doc is None or not corpus.can_read(email, doc):
            raise ToolError(NOT_FOUND)
        return corpus.as_result(doc)

    return mcp
