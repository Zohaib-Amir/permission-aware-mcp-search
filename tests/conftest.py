import pytest
from mcp_http import Session, auth_headers, id_token, serve


@pytest.fixture
async def http():
    """The server in open-auth mode (no trusted_issuers), like most local setups."""
    async with serve() as client:
        yield client


@pytest.fixture
def connect(http):
    """connect("alice@example.com") opens an MCP session as Alice.

    connect(None) sends no credentials. Pass headers= to send exactly those.
    """

    async def _connect(email, style="bearer", headers=None):
        if headers is None:
            headers = auth_headers(id_token(email), style) if email else {}
        return await Session(http, headers, user=email).open()

    return _connect
