"""Local development client: serves index.html and forwards requests to the ingestion API.

Run from the uepp folder:   uv run python ../client/server.py

It starts the API itself with a random, throwaway token secret and adds that token to forwarded
requests, so no login and no secret in the browser. It listens on 127.0.0.1 only.
Never deploy it: anyone who can open the page can upload as the tenant below.
"""
import os
import re
import secrets
import subprocess
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import httpx
import jwt

HERE = Path(__file__).resolve().parent
UEPP = HERE.parent / "uepp"
PORT, API_PORT = 5173, 8000
API = f"http://127.0.0.1:{API_PORT}"
TENANT, USER, ISSUER = "trial", "local-user", "uepp-local-client"
SECRET = secrets.token_urlsafe(48)
MAX_BYTES = 201 * 1024 * 1024

ID = r"[0-9a-fA-F-]{36}"
GET_ROUTES = re.compile(rf"/runs/{ID}")
POST_ROUTES = re.compile(rf"/documents|/documents/{ID}/ingest")


def token() -> str:
    claims = {"sub": USER, "aud": "authenticated", "iss": ISSUER, "exp": int(time.time()) + 300,
              "app_metadata": {"tenant_id": TENANT}}
    return jwt.encode(claims, SECRET, algorithm="HS256")


class Handler(BaseHTTPRequestHandler):
    def reply(self, status: int, body: bytes, content_type: str = "application/json") -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def fail(self, status: int, message: str) -> None:
        self.reply(status, ('{"error": {"message": "%s"}}' % message).encode())

    def local_host(self) -> bool:
        """Refuses other host names, so another website cannot reach this server through DNS tricks."""
        return self.headers.get("Host") in (f"127.0.0.1:{PORT}", f"localhost:{PORT}")

    def forward(self, method: str, **kwargs) -> None:
        headers = {"Authorization": f"Bearer {token()}", **kwargs.pop("headers", {})}
        try:
            response = httpx.request(method, API + self.path, headers=headers, timeout=300, **kwargs)
        except httpx.HTTPError:
            return self.fail(502, "The ingestion API is not reachable")
        self.reply(response.status_code, response.content,
                   response.headers.get("content-type", "application/json"))

    def do_GET(self) -> None:
        if not self.local_host():
            return self.fail(403, "Forbidden")
        if self.path == "/":
            return self.reply(200, (HERE / "index.html").read_bytes(), "text/html; charset=utf-8")
        if GET_ROUTES.fullmatch(self.path):
            return self.forward("GET")
        self.fail(404, "Not found")

    def do_POST(self) -> None:
        # The custom header cannot be sent by a form on another website.
        if not self.local_host() or self.headers.get("X-UEPP-Client") != "1":
            return self.fail(403, "Forbidden")
        if not POST_ROUTES.fullmatch(self.path):
            return self.fail(404, "Not found")
        length = int(self.headers.get("Content-Length") or 0)
        if length > MAX_BYTES:
            return self.fail(413, "File is too large")
        content_type = self.headers.get("Content-Type")
        self.forward("POST", content=self.rfile.read(length),
                     headers={"Content-Type": content_type} if content_type else {})

    def log_message(self, *args) -> None:
        pass


def main() -> None:
    env = {**os.environ, "UEPP_SUPABASE_JWKS_URL": "", "UEPP_SUPABASE_JWT_SECRET": SECRET,
           "UEPP_SUPABASE_JWT_ISSUER": ISSUER}
    server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    api = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "uepp.main_ingestion:app", "--port", str(API_PORT)], cwd=UEPP, env=env)
    print(f"Open http://127.0.0.1:{PORT}  (Ctrl+C to stop)", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        api.terminate()


if __name__ == "__main__":
    main()
