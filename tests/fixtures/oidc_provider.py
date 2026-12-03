"""Loopback-only OIDC fixture for exercising Django's real authorization-code client."""
import base64
import hashlib
import json
import secrets
from http.server import BaseHTTPRequestHandler, HTTPServer
from time import time
from urllib.parse import parse_qs, urlencode, urlsplit

from joserfc import jwt
from joserfc.jwk import RSAKey

PORT = 8765
ISSUER = f"http://127.0.0.1:{PORT}"
CLIENT = "agencyflow-browser-fixture"
SECRET = "fixture-not-a-production-secret"
KEY = RSAKey.generate_key(2048, private=True, parameters={"kid": "fixture"})
CODES = {}
BAD_NEXT = False
CLIENT_NEXT = False


class FixtureProvider(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def send_json(self, body, status=200):
        raw = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        global BAD_NEXT, CLIENT_NEXT

        url = urlsplit(self.path)
        if url.path == "/.well-known/openid-configuration":
            self.send_json({
                "issuer": ISSUER, "authorization_endpoint": f"{ISSUER}/authorize",
                "token_endpoint": f"{ISSUER}/token", "jwks_uri": f"{ISSUER}/jwks",
                "id_token_signing_alg_values_supported": ["RS256"],
            })
        elif url.path == "/jwks":
            self.send_json({"keys": [KEY.as_dict(private=False)]})
        elif url.path == "/authorize":
            fields = {key: values[0] for key, values in parse_qs(url.query).items()}
            if (
                fields.get("client_id") != CLIENT or fields.get("code_challenge_method") != "S256"
                or not fields.get("nonce") or not fields.get("state")
                or fields.get("redirect_uri") != "http://127.0.0.1:5173/auth/oidc/callback/"
            ):
                self.send_json({"error": "invalid_request"}, 400)
                return
            code = secrets.token_urlsafe(24)
            fields["fixture_mode"] = "bad-signature" if BAD_NEXT else ""
            BAD_NEXT = False
            fields["client_fixture"] = CLIENT_NEXT
            CLIENT_NEXT = False
            CODES[code] = fields
            self.send_response(302)
            self.send_header("Location", fields["redirect_uri"] + "?" + urlencode({
                "code": code, "state": fields["state"],
            }))
            self.end_headers()
        else:
            self.send_json({}, 404)

    def do_POST(self):
        global BAD_NEXT, CLIENT_NEXT

        if self.path == "/fixture/next-client":
            CLIENT_NEXT = True
            self.send_json({"ready": True})
            return
        if self.path == "/fixture/next-invalid-signature":
            BAD_NEXT = True
            self.send_json({"ready": True})
            return
        if self.path != "/token":
            self.send_json({}, 404)
            return
        fields = {key: values[0] for key, values in parse_qs(
            self.rfile.read(int(self.headers["Content-Length"])).decode(),
        ).items()}
        expected = "Basic " + base64.b64encode(f"{CLIENT}:{SECRET}".encode()).decode()
        if self.headers.get("Authorization") != expected:
            self.send_json({"error": "invalid_client"}, 401)
            return
        stored = CODES.pop(fields.get("code"), None)
        verifier = fields.get("code_verifier", "")
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
        if not stored or challenge != stored.get("code_challenge") or fields.get("redirect_uri") != stored["redirect_uri"]:
            self.send_json({"error": "invalid_grant"}, 400)
            return
        now = int(time())
        token = jwt.encode({"alg": "RS256", "kid": "fixture"}, {
            "iss": ISSUER, "sub": "fictional-browser-client" if stored["client_fixture"] else "fictional-browser-owner", "aud": CLIENT, "iat": now, "exp": now + 90,
            "nonce": stored["nonce"], "auth_time": now, "acr": "fixture-mfa",
            "email": "browser-client@example.test" if stored["client_fixture"] else "browser-owner@example.test", "email_verified": True,
        }, KEY)
        if stored.get("fixture_mode") == "bad-signature":
            head, claims, signature = token.split(".")
            token = ".".join((head, claims, ("A" if signature[0] != "A" else "B") + signature[1:]))
        self.send_json({"token_type": "Bearer", "access_token": secrets.token_urlsafe(24), "id_token": token})


if __name__ == "__main__":
    HTTPServer(("127.0.0.1", PORT), FixtureProvider).serve_forever()
