"""With trusted_issuers set, the SDK checks the ID token's signature.

A small OIDC issuer (discovery document and key set only) runs on 127.0.0.1
for these tests, so the SDK's own verification code runs unchanged and no
outside network is used.
"""

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from jwt.algorithms import RSAAlgorithm
from mcp_http import INITIALIZE, Session, auth_headers, serve

KID = "test-key"


def new_key():
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


@pytest.fixture(scope="module")
def issuer():
    key = new_key()
    jwk = {**RSAAlgorithm.to_jwk(key.public_key(), as_dict=True), "kid": KID, "alg": "RS256"}

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            documents = {
                "/.well-known/openid-configuration": {"issuer": url, "jwks_uri": url + "/jwks"},
                "/jwks": {"keys": [jwk]},
            }
            body = json.dumps(documents.get(self.path)).encode()
            self.send_response(200 if self.path in documents else 404)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    url = f"http://127.0.0.1:{httpd.server_port}"
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield SimpleNamespace(url=url, key=key)
    httpd.shutdown()


def claims(issuer, **extra):
    return {"iss": issuer.url, "email": "alice@example.com", "exp": time.time() + 300, **extra}


@pytest.mark.parametrize("style", ["bearer", "x-north-id-token"])
async def test_token_signed_by_trusted_issuer_is_accepted(issuer, style):
    token = jwt.encode(claims(issuer), issuer.key, algorithm="RS256", headers={"kid": KID})
    async with serve(trusted_issuers=[issuer.url]) as http:
        alice = await Session(http, auth_headers(token, style), "alice@example.com").open()
        assert await alice.search_ids("revenue forecast") == ["fin-001", "fin-002", "all-001", "shr-001"]


@pytest.mark.parametrize(
    "make_token",
    [
        pytest.param(lambda i: jwt.encode(claims(i), key=None, algorithm="none"), id="unsigned"),
        pytest.param(
            lambda i: jwt.encode(claims(i), new_key(), algorithm="RS256", headers={"kid": KID}),
            id="signed-with-another-key",
        ),
        pytest.param(
            lambda i: jwt.encode(claims(i, exp=time.time() - 60), i.key, algorithm="RS256", headers={"kid": KID}),
            id="expired",
        ),
    ],
)
async def test_bad_token_gets_401(issuer, make_token):
    headers = auth_headers(make_token(issuer), "x-north-id-token")
    async with serve(trusted_issuers=[issuer.url]) as http:
        response = await http.post("/mcp", headers=headers, json=INITIALIZE)
    assert response.status_code == 401, response.text
