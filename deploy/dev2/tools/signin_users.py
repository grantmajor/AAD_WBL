"""Manage who mb-signin can sign in to Metabase. Run on the server from deploy/dev2.

  python3 -I tools/signin_users.py . list
  python3 -I tools/signin_users.py . add PID FIRST LAST [--admin]
  python3 -I tools/signin_users.py . rotate PID
  python3 -I tools/signin_users.py . remove PID

add     creates the Metabase account PID@vt.edu if it doesn't exist, sets a new
        random password and saves it to secrets/signin/PID for mb-signin.
rotate  sets a new random password (use after any suspected exposure).
remove  deactivates the Metabase account and deletes its password file.

Also add or remove the PID in the VT login gate's allowlist; the gate decides who
gets past VT login, this decides who gets into Metabase. Signs in to Metabase as
the break-glass admin (secrets/mb_admin_pw). Prints no passwords.
"""
from __future__ import annotations

import json
import os
import secrets
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path(".").resolve()
ENV = dict(l.split("=", 1) for l in (ROOT / ".env").read_text().split() if "=" in l)
BASE = f"http://127.0.0.1:{ENV['WBL_ORIG_PORT']}"
SIGNIN_DIR = ROOT / "secrets" / "signin"
ADMIN_EMAIL = os.environ.get("MB_BREAKGLASS_EMAIL", "wbl-orig-admin@example.com")
DOMAIN = "vt.edu"
session = None


def api(method, path, body=None):
    request = urllib.request.Request(BASE + path, method=method,
                                     data=None if body is None else json.dumps(body).encode())
    request.add_header("Content-Type", "application/json")
    if session:
        request.add_header("X-Metabase-Session", session)
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            raw = response.read()
            return json.loads(raw) if raw else None
    except urllib.error.HTTPError as error:
        raise SystemExit(f"Metabase API {method} {path}: HTTP {error.code}") from None


def users():
    return {u["email"]: u for u in api("GET", "/api/user?include_deactivated=true")["data"]}


def write_password(pid, password):
    SIGNIN_DIR.mkdir(mode=0o755, exist_ok=True)
    SIGNIN_DIR.chmod(0o755)  # inside secrets/ (700); the container user must read it
    path = SIGNIN_DIR / pid
    path.write_text(password + "\n")
    path.chmod(0o644)


def set_password(user_id, pid):
    # Random, plus one digit and both cases so it always meets Metabase's complexity rule.
    password = secrets.token_urlsafe(24) + "7aA"
    api("PUT", f"/api/user/{user_id}/password", {"password": password})
    write_password(pid, password)


def main():
    global session
    args = sys.argv[2:]
    if not args or args[0] not in {"list", "add", "rotate", "remove"}:
        raise SystemExit(__doc__)
    admin_pw = (ROOT / "secrets" / "mb_admin_pw").read_text().strip()
    session = api("POST", "/api/session", {"username": ADMIN_EMAIL, "password": admin_pw})["id"]
    try:
        everyone = users()
        command, rest = args[0], args[1:]
        if command == "list":
            files = {p.name for p in SIGNIN_DIR.glob("*")} if SIGNIN_DIR.exists() else set()
            for email, u in sorted(everyone.items()):
                pid = email.split("@")[0]
                print(f"{email:32} admin={u['is_superuser']!s:5} active={u['is_active']!s:5} "
                      f"signin={'yes' if pid in files else 'no'}")
            return
        pid = rest[0].lower() if rest else raise_usage()
        email = f"{pid}@{DOMAIN}"
        user = everyone.get(email)
        if command == "add":
            if len(rest) < 3:
                raise_usage()
            if user is None:
                user = api("POST", "/api/user", {"email": email, "first_name": rest[1], "last_name": rest[2]})
                print(f"created {email}")
            elif not user["is_active"]:
                api("PUT", f"/api/user/{user['id']}/reactivate")
                print(f"reactivated {email}")
            if "--admin" in rest:
                api("PUT", f"/api/user/{user['id']}", {"is_superuser": True})
            set_password(user["id"], pid)
            print(f"{email}: sign-in ready (admin={'--admin' in rest or user.get('is_superuser', False)})")
        elif command == "rotate":
            if user is None:
                raise SystemExit(f"{email} has no Metabase account; use add")
            set_password(user["id"], pid)
            print(f"{email}: password rotated")
        elif command == "remove":
            (SIGNIN_DIR / pid).unlink(missing_ok=True)
            if user is not None and user["is_active"]:
                api("DELETE", f"/api/user/{user['id']}")
            print(f"{email}: deactivated and sign-in removed")
    finally:
        api("DELETE", "/api/session")


def raise_usage():
    raise SystemExit(__doc__)


if __name__ == "__main__":
    main()
