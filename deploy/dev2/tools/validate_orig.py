"""Validate the restored AAD Dashboard through the local API. Prints statuses and counts only."""
import json, pathlib, sys, urllib.error, urllib.request
P = pathlib.Path(sys.argv[1]).resolve()
port = dict(l.split("=", 1) for l in (P / ".env").read_text().split() if "=" in l)["WBL_ORIG_PORT"]
BASE = f"http://127.0.0.1:{port}"
SECRET = lambda n: (P / "secrets" / n).read_text().strip()
sess = None
def api(m, path, body=None):
    r = urllib.request.Request(BASE + path, method=m, data=None if body is None else json.dumps(body).encode())
    r.add_header("Content-Type", "application/json")
    if sess: r.add_header("X-Metabase-Session", sess)
    try:
        with urllib.request.urlopen(r, timeout=180) as x:
            raw = x.read(); return json.loads(raw) if raw else None
    except urllib.error.HTTPError as e:
        raise SystemExit(f"API {m} {path}: HTTP {e.code}") from None
sess = api("POST", "/api/session", {"username": "wbl-orig-admin@example.com", "password": SECRET("mb_admin_pw")})["id"]
print("break-glass admin login: ok")
if "--set-db" in sys.argv:
    db = api("GET", "/api/database/2")
    det = {"host": "db", "port": 5432, "dbname": "aad_data_management", "user": "wbl_reader",
           "password": SECRET("wbl_reader_pw"), "ssl": False, "tunnel-enabled": False,
           "advanced-options": False, "schema-filters-type": "all"}
    api("PUT", "/api/database/2", {"name": db["name"], "engine": "postgres", "details": det})
    print("data source 2 repointed to wbl_reader (connection test passed on save)")
d = api("GET", "/api/dashboard/2")
cards = [dc for dc in d["dashcards"] if dc.get("card_id")]
print(f"dashboard 2 {d['name']!r}: archived={d.get('archived')} tabs={len(d.get('tabs') or [])} dashcards={len(d['dashcards'])} question_cards={len(cards)} params={[p['name'] for p in d.get('parameters', [])]}")
def run(dc, params):
    try:
        r = api("POST", f"/api/dashboard/2/dashcard/{dc['id']}/card/{dc['card_id']}/query", {"parameters": params})
        return r.get("status"), len((r.get("data") or {}).get("rows") or []), (r.get("error") is not None)
    except SystemExit as e:
        return str(e), 0, True
fails, empty = 0, 0
for dc in cards:
    st, n, err = run(dc, [])
    if st != "completed" or err: fails += 1; print(f"  FAIL card {dc['card_id']} {dc['card']['name']!r}: {st}")
    elif n == 0: empty += 1
print(f"unfiltered: {len(cards)-fails}/{len(cards)} completed, {empty} returned 0 rows")
for p in d.get("parameters", []):
    vals = None
    try:
        v = api("GET", f"/api/dashboard/2/params/{p['id']}/values")
        vals = [x[0] if isinstance(x, list) else x for x in (v.get("values") or [])]
    except SystemExit as e:
        print(f"  filter {p['name']!r}: values lookup {e}")
    value = ([vals[0]] if vals else None) if not p["type"].startswith("date") else "past5years"
    mapped = [dc for dc in cards if any(m["parameter_id"] == p["id"] for m in dc.get("parameter_mappings") or [])]
    if value is None:
        print(f"  filter {p['name']!r}: no values; {len(mapped)} cards mapped"); continue
    ok = 0
    for dc in mapped:
        tgt = next(m["target"] for m in dc["parameter_mappings"] if m["parameter_id"] == p["id"])
        st, n, err = run(dc, [{"id": p["id"], "type": p["type"], "value": value, "target": tgt}])
        ok += (st == "completed" and not err)
    print(f"  filter {p['name']!r} ({p['type']}): {len(vals) if vals is not None else 'n/a'} values; applied to {len(mapped)} mapped cards -> {ok} completed")
    fails += len(mapped) - ok
users = api("GET", "/api/user?include_deactivated=true")["data"]
print("users:", [(u["email"], u["is_superuser"], u["is_active"]) for u in users])
print("VALIDATION:", "PASS" if fails == 0 else f"FAIL ({fails})")
sys.exit(0 if fails == 0 else 1)
