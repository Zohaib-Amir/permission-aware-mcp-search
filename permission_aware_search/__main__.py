"""Run the server over streamable HTTP on http://127.0.0.1:5222/mcp.

Set TRUSTED_ISSUERS to a comma-separated list of OIDC issuer URLs to have the
SDK check token signatures. Without it, tokens are decoded but not verified.
"""

import os

from .server import build_server

issuers = [i for i in os.environ.get("TRUSTED_ISSUERS", "").split(",") if i]
build_server(trusted_issuers=issuers or None).run(
    transport="streamable-http", host="127.0.0.1", port=5222
)
