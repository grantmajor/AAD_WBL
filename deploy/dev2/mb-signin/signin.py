"""Metabase sign-in through VT CAS for dev2.aad.vt.edu.

Metabase Open Source has no CAS or SAML login, so people would otherwise sign in
twice: VT login at the gate, then a separate Metabase password. This service
removes the second step. nginx sends it two kinds of request:

  GET /_mb/check   nginx auth_request for full page loads. Answers
                   401 when the VT login gate has no session (nginx sends the
                       browser to VT login),
                   403 when the person is signed in to VT but has no valid
                       Metabase session (nginx sends the browser to /_mb/signin),
                   200 otherwise.
  GET /_mb/signin/<page>  Reached only after the gate has approved the request; nginx
                   passes the gate's X-Auth-Email. Signs that person in to
                   Metabase with a random password that only the server knows
                   (one file per PID in SIGNIN_DIR), passes Metabase's own
                   session cookies back to the browser and redirects to the
                   page they asked for (<page>, e.g. /_mb/signin/dashboard/2).

A person with no password file is never signed in automatically; they see a
message to ask AAD IT. Nobody types or sees these passwords. Manage them with
tools/signin_users.py. Standard library only. See docs/DEV2_DEPLOYMENT.md.
"""
from __future__ import annotations

import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

MB_URL = os.environ.get("MB_URL", "http://127.0.0.1:3000").rstrip("/")
GATE_CHECK_URL = os.environ.get("GATE_CHECK_URL", "http://127.0.0.1:8096/_gate/check")
SIGNIN_DIR = Path(os.environ.get("SIGNIN_DIR", "/run/signin"))
EMAIL_DOMAIN = os.environ.get("EMAIL_DOMAIN", "vt.edu")
PUBLIC_HOST = os.environ.get("PUBLIC_HOST", "dev2.aad.vt.edu")
LISTEN = os.environ.get("LISTEN", "127.0.0.1:8098")
TRY_COOKIE = "wbl_mb_try"  # stops a redirect loop if a browser refuses cookies
PID_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{0,31}$")


def pid_from_email(email: str | None) -> str | None:
    """Return the PID from 'pid@vt.edu', or None for anything else."""
    if not email or "@" not in email:
        return None
    pid, _, domain = email.strip().lower().partition("@")
    if domain != EMAIL_DOMAIN or not PID_RE.match(pid):
        return None
    return pid


def safe_redirect(value: str | None) -> str:
    """Only same-site paths; never back into the sign-in or gate paths."""
    if not value or not value.startswith("/") or value.startswith(("//", "/\\")):
        return "/"
    if value.startswith(("/_mb/", "/_gate/", "/auth/")):
        return "/"
    return value


def target_from_path(raw: str) -> str:
    """'/_mb/signin/dashboard/2?tab=3' -> '/dashboard/2?tab=3'."""
    parts = urllib.parse.urlsplit(raw)
    page = parts.path[len("/_mb/signin"):] or "/"
    return page + (f"?{parts.query}" if parts.query else "")


def password_for(pid: str) -> str | None:
    path = SIGNIN_DIR / pid
    try:
        return path.read_text(encoding="utf-8").strip() or None
    except OSError:
        return None


def _forward_headers(headers) -> dict[str, str]:
    return {
        "Host": PUBLIC_HOST,
        "X-Forwarded-Host": PUBLIC_HOST,
        "X-Forwarded-Proto": "https",
        **({"Cookie": headers["Cookie"]} if headers.get("Cookie") else {}),
    }


def _status(request: urllib.request.Request) -> int:
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            return response.status
    except urllib.error.HTTPError as error:
        return error.code


class Handler(BaseHTTPRequestHandler):
    server_version = "wbl-mb-signin"

    def log_message(self, fmt, *args):  # one line per decision instead
        pass

    def _send(self, status: int, body: str = "", headers=()) -> None:
        data = body.encode()
        self.send_response(status)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        for name, value in headers:
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        path = urllib.parse.urlsplit(self.path).path
        if path == "/_mb/health":
            return self._send(200, "ok")
        if path == "/_mb/check":
            return self._check()
        if path == "/_mb/signin" or path.startswith("/_mb/signin/"):
            return self._signin()
        return self._send(404, "not found")

    def _check(self):
        # 1. VT login gate. Asked without Accept: text/html so it answers 200 or 401.
        gate = urllib.request.Request(GATE_CHECK_URL, headers={
            **({"Cookie": self.headers["Cookie"]} if self.headers.get("Cookie") else {}),
            "Accept": "application/json",
        })
        gate_status = _status(gate)
        if gate_status != 200:
            return self._send(401)
        # 2. Metabase session still valid?
        if _status(urllib.request.Request(MB_URL + "/api/user/current",
                                          headers=_forward_headers(self.headers))) == 200:
            return self._send(200)
        if f"{TRY_COOKIE}=1" in self.headers.get("Cookie", ""):
            return self._send(200)  # just tried; let Metabase show its own page
        return self._send(403)

    def _signin(self):
        target = safe_redirect(target_from_path(self.path))
        pid = pid_from_email(self.headers.get("X-Auth-Email"))
        if not pid:
            print("signin: refused: no VT identity from the gate", flush=True)
            return self._send(403, "Sign-in failed: VT login did not identify you. Reload the page to try again.")
        password = password_for(pid)
        if not password:
            print(f"signin: {pid}: no dashboard account", flush=True)
            return self._send(403, "Your VT login worked, but you don't have a dashboard account yet. Ask AAD IT for access.")
        request = urllib.request.Request(
            MB_URL + "/api/session", method="POST",
            data=json.dumps({"username": f"{pid}@{EMAIL_DOMAIN}", "password": password}).encode(),
            headers={"Content-Type": "application/json", **_forward_headers({})},
        )
        try:
            with urllib.request.urlopen(request, timeout=20) as response:
                cookies = response.headers.get_all("Set-Cookie") or []
        except urllib.error.HTTPError as error:
            print(f"signin: {pid}: Metabase refused the sign-in (HTTP {error.code})", flush=True)
            return self._send(502, "Sign-in to the dashboard failed. Tell AAD IT.")
        except OSError as error:
            print(f"signin: {pid}: Metabase unreachable ({type(error).__name__})", flush=True)
            return self._send(502, "The dashboard is not responding. Try again in a minute.")
        print(f"signin: {pid}: signed in", flush=True)
        headers = [("Set-Cookie", c) for c in cookies]
        headers.append(("Set-Cookie", f"{TRY_COOKIE}=1; Path=/; Max-Age=30; Secure; HttpOnly; SameSite=Lax"))
        headers.append(("Location", target))
        return self._send(302, "", headers)


def main() -> None:
    host, _, port = LISTEN.rpartition(":")
    server = ThreadingHTTPServer((host, int(port)), Handler)
    print(f"mb-signin listening on {LISTEN}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        sys.exit(0)


if __name__ == "__main__":
    main()
