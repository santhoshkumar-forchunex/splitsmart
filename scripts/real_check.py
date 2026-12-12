"""Real end-to-end check against a running server (Phase 5).

Starts `uvicorn app.main:app` on a throw-away database, loads the demo data, calls every
endpoint over HTTP, compares the settle-up plan with a hand calculation, checks that the
balances sum to exactly 0, and stops the server. Uses only the standard library.

Run:  python scripts/real_check.py            (exit code 0 = all checks passed)
"""

import csv
import io
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PORT = int(os.environ.get("REALCHECK_PORT", "8100"))
BASE = f"http://127.0.0.1:{PORT}"
DB_FILE = ROOT / "realcheck.db"
SERVER_LOG = ROOT / "realcheck_server.log"  # git-ignored; the server's request log for this run

# Hand calculation for "Goa 2026" (all INR). Share of each expense per member:
#               Aarav     Diya      Kabir     Meera     Rohan     paid by
#  Flights      5000.00   5000.00   5000.00   5000.00   5000.00   Aarav 25000
#  Villa        8000.00   8000.00   8000.00   8000.00   8000.00   Diya  40000
#  Welcome din. 1250.00   1250.00   1250.00   1250.00   1250.00   Kabir  6250
#  Scooters      750.00    750.00    500.00    500.00    500.00   Rohan  3000 (exact)
#  Parasailing  2500.00      -      2500.00   2500.00      -      Meera  7500
#  Breakfast     333.34    333.33      -         -       333.33   Aarav  1000 (100/3 rounding)
#  Spice tour   1200.00   1000.00    600.00    600.00    600.00   Kabir  4000 (30/25/15/15/15 %)
#  Club night   2000.00   1500.00   2500.00   1000.00   2000.00   Rohan  9000 (exact)
#  Seafood       900.00    900.00    900.00    900.00    900.00   Diya   4500
#  Taxi         1375.00   1375.00   1375.00    687.50    687.50   Meera  5500 (25/25/25/12.5/12.5 %)
#  Groceries     469.00    469.00    469.00    469.00    469.00   Aarav  2345
#  Farewell        -         -      2666.40   2666.40   2667.20   Kabir  8000 (33.33/33.33/33.34 %)
#  Share total 23777.34  20577.33  25760.40  23572.90  22407.03  = 116095.00
#  Paid        28345.00  44500.00  18250.00  13000.00  12000.00  = 116095.00
#  Net         +4567.66 +23922.67  -7510.40 -10572.90 -10407.03  = 0.00
EXPECTED_SHARE = {"Aarav": 2377734, "Diya": 2057733, "Kabir": 2576040, "Meera": 2357290, "Rohan": 2240703}
EXPECTED_PAID = {"Aarav": 2834500, "Diya": 4450000, "Kabir": 1825000, "Meera": 1300000, "Rohan": 1200000}
EXPECTED_NET = {"Aarav": 456766, "Diya": 2392267, "Kabir": -751040, "Meera": -1057290, "Rohan": -1040703}
# Greedy by hand: biggest creditor Diya (+23922.67), biggest debtor Meera (-10572.90) -> Meera pays
# Diya 10572.90 (Diya +13349.77); Rohan (-10407.03) pays Diya 10407.03 (Diya +2942.74); Kabir
# (-7510.40) pays the biggest creditor Aarav 4567.66 (Kabir -2942.74); Kabir pays Diya 2942.74.
# No pair of members sums to 0 (and the complement of a zero-sum set is zero-sum), so the five
# members form one zero-sum group: the minimum is 5 - 1 = 4 payments.
EXPECTED_PLAN = [
    "Meera pays Diya 10572.90",
    "Rohan pays Diya 10407.03",
    "Kabir pays Aarav 4567.66",
    "Kabir pays Diya 2942.74",
]

results: list[tuple[bool, str]] = []


def check(condition: bool, label: str) -> None:
    results.append((bool(condition), label))
    print(f"  [{'PASS' if condition else 'FAIL'}] {label}")


TOKENS: dict[str, str] = {}  # who -> session token


def call(method: str, path: str, body=None, who: str | None = "owner"):
    """HTTP call as `who` (a registered test user) or anonymously (who=None)."""
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(BASE + path, data=data, method=method)
    if data is not None:
        req.add_header("Content-Type", "application/json")
    if who and who in TOKENS:
        req.add_header("Authorization", f"Bearer {TOKENS[who]}")
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            raw = resp.read().decode()
            ctype = resp.headers.get("Content-Type", "")
            return resp.status, (json.loads(raw) if "json" in ctype and raw else raw), dict(resp.headers)
    except urllib.error.HTTPError as err:
        raw = err.read().decode()
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError:
            payload = raw
        return err.code, payload, dict(err.headers)


def remove_db_file() -> None:
    """Delete the throw-away database. On Windows the file can stay locked for a moment after
    the server stops (venv launcher child exiting, antivirus scan), so retry for a while."""
    for _ in range(100):
        try:
            DB_FILE.unlink(missing_ok=True)
            return
        except PermissionError:
            time.sleep(0.2)
    raise SystemExit(f"Could not delete {DB_FILE.name}: it is locked by another process.")


def start_server() -> subprocess.Popen:
    remove_db_file()
    env = os.environ | {"SPLITSMART_DB": str(DB_FILE)}
    # Write the server output to a file: an unread pipe fills up and then blocks the server.
    with SERVER_LOG.open("wb") as log_file:
        proc = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "app.main:app", "--port", str(PORT), "--log-level", "warning"],
            cwd=ROOT,
            env=env,
            stdout=log_file,
            stderr=subprocess.STDOUT,
        )
    for _ in range(50):
        try:
            if call("GET", "/api/health")[0] == 200:
                return proc
        except (urllib.error.URLError, ConnectionError):
            pass
        time.sleep(0.2)
    proc.kill()
    proc.wait(timeout=10)
    raise SystemExit("Server did not start: " + SERVER_LOG.read_text(encoding="utf-8", errors="replace"))


BROWSERS = [
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    "/usr/bin/google-chrome",
    "/usr/bin/chromium",
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
]


def frontend_check(gid: int) -> None:
    """Load the page in a headless Chromium browser and check the rendered DOM.

    Skipped (not failed) when no Chromium-based browser is installed.
    """
    browser = next((b for b in BROWSERS if Path(b).exists()), None)
    if browser is None:
        print("  [SKIP] no Edge/Chrome found; frontend render check skipped")
        return
    profile = ROOT / ".realcheck-browser"
    dom = None
    for attempt in (1, 2):  # a headless browser occasionally hangs on Windows: retry once
        try:
            dom = subprocess.run(
                [
                    browser,
                    "--headless=new",
                    "--disable-gpu",
                    f"--user-data-dir={profile}",
                    "--virtual-time-budget=5000",
                    "--dump-dom",
                    f"{BASE}/#group={gid}",
                ],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=60,
            ).stdout
            break
        except subprocess.TimeoutExpired:
            print(f"  [WARN] headless browser did not answer within 60 s (attempt {attempt})")
        finally:
            shutil.rmtree(profile, ignore_errors=True)
    if dom is None:
        # The browser, not the app, failed; the API checks continue. The E2E tests cover the UI.
        print("  [SKIP] frontend render check skipped: the headless browser hung twice")
        return
    # The browser has no session, so the app must show the login screen and nothing else.
    # The logged-in UI is covered by the Playwright end-to-end tests (tests/e2e).
    login_visible = 'id="auth-view" class="auth-view"' in dom and 'id="auth-view" class="auth-view" hidden' not in dom
    check(login_visible, "logged-out page shows the login screen")
    check('id="app-view" class="layout" hidden' in dom, "logged-out page hides the trips")
    check(not any(t in dom for t in EXPECTED_PLAN), "logged-out page leaks no trip data")
    check('role="alert" hidden' in dom, "no error banner on the page")


def brute_force_min_payments(values: list[int]) -> int:
    values = [v for v in values if v]

    def partitions(items):
        if not items:
            yield []
            return
        first, rest = items[0], items[1:]
        for part in partitions(rest):
            for i in range(len(part)):
                yield part[:i] + [[first] + part[i]] + part[i + 1 :]
            yield [[first]] + part

    best = max(len(p) for p in partitions(values) if all(sum(x) == 0 for x in p)) if values else 0
    return len(values) - best


def run_checks() -> None:
    print("\n== Meta and frontend")
    status, body, headers = call("GET", "/api/health")
    check(
        status == 200 and body["status"] == "ok" and body["database"] == "ok",
        "GET /api/health -> 200, database answers SELECT 1",
    )
    check(
        body["schema"] == body["expected_schema"] is not None,
        f"schema migrated to the latest revision ({body['schema']})",
    )
    check(len(headers.get("x-request-id", "")) == 32, "responses carry an X-Request-ID")
    status, body, _ = call("GET", "/")
    check(status == 200 and "SplitSmart" in body, "GET / serves the single-page app")
    check(
        call("GET", "/static/app.js")[0] == 200 and call("GET", "/static/styles.css")[0] == 200,
        "static JS and CSS served",
    )
    status, body, _ = call("GET", "/openapi.json")
    check(status == 200 and "/api/groups/{group_id}/settle-up" in body["paths"], "OpenAPI schema lists the endpoints")

    print("\n== Accounts and access")
    status, body, _ = call("GET", "/api/groups", who=None)
    check(status == 401 and body["detail"] == "Please log in.", "GET /api/groups without login -> 401")
    for who, email in (("owner", "diya@example.com"), ("friend", "kabir@example.com")):
        payload = {"email": email, "name": email.split("@")[0].title(), "password": "realcheck-pass-1"}
        status, body, _ = call("POST", "/api/auth/register", payload, who=None)
        check(status == 201 and body["token"], f"POST /api/auth/register ({email}) -> 201 + token")
        TOKENS[who] = body["token"]
    wrong = {"email": "diya@example.com", "password": "wrong-pass"}
    status, body, _ = call("POST", "/api/auth/login", wrong, who=None)
    check(status == 401 and body["detail"] == "Invalid email or password.", "wrong password -> 401, generic message")
    status, body, _ = call("GET", "/api/auth/me")
    check(status == 200 and body["email"] == "diya@example.com", "GET /api/auth/me with Bearer token")

    print("\n== Demo data")
    status, demo, _ = call("POST", "/api/demo")
    check(
        status == 201 and demo["name"] == "Goa 2026" and len(demo["members"]) == 5,
        "POST /api/demo -> Goa 2026 with 5 members",
    )
    gid = demo["id"]
    names = {m["id"]: m["name"] for m in demo["members"]}
    ids = {v: k for k, v in names.items()}
    status, groups, _ = call("GET", "/api/groups")
    check(
        status == 200 and any(g["id"] == gid and g["expense_count"] == 12 for g in groups),
        "GET /api/groups shows 12 expenses",
    )
    status, group, _ = call("GET", f"/api/groups/{gid}")
    check(status == 200 and group["currency"] == "INR", "GET /api/groups/{id}")
    status, expenses, _ = call("GET", f"/api/groups/{gid}/expenses")
    check(status == 200 and len(expenses) == 12, "GET expenses -> 12")
    check({e["split_type"] for e in expenses} == {"equal", "exact", "percent"}, "demo uses all three split types")
    check(
        all(sum(s["share_cents"] for s in e["splits"]) == e["amount_cents"] for e in expenses),
        "every expense's shares add up exactly to its amount",
    )
    status, one, _ = call("GET", f"/api/groups/{gid}/expenses/{expenses[0]['id']}")
    check(status == 200 and one == expenses[0], "GET a single expense")

    print("\n== Balances vs hand calculation")
    # Independent recomputation from the raw expense data returned by the API.
    paid = {n: 0 for n in ids}
    share = {n: 0 for n in ids}
    for e in expenses:
        paid[e["payer_name"]] += e["amount_cents"]
        for s in e["splits"]:
            share[s["member_name"]] += s["share_cents"]
    check(paid == EXPECTED_PAID, "paid per member matches the hand calculation")
    check(share == EXPECTED_SHARE, "share per member matches the hand calculation")
    status, bal, _ = call("GET", f"/api/groups/{gid}/balances")
    net = {b["name"]: b["net_cents"] for b in bal["balances"]}
    check(net == EXPECTED_NET, f"net balances match the hand calculation {EXPECTED_NET}")
    check(sum(net.values()) == 0 and bal["sum_cents"] == 0, "sum of all balances is exactly 0 (integer cents)")
    for b in bal["balances"]:
        paid_txt, share_txt = f"{b['paid_cents'] / 100:>10.2f}", f"{b['owed_cents'] / 100:>10.2f}"
        print(f"      {b['name']:<6} paid {paid_txt}  share {share_txt}  net {b['net']:>10}")

    print("\n== Settle-up vs hand calculation")
    status, plan, _ = call("GET", f"/api/groups/{gid}/settle-up")
    texts = [p["text"] for p in plan["payments"]]
    for t in texts:
        print(f"      {t}")
    check(texts == EXPECTED_PLAN, "settle-up plan equals the hand-calculated plan")
    check(
        plan["payment_count"] == brute_force_min_payments(list(net.values())) == 4,
        "plan is minimal (brute force over all partitions agrees: 4 payments)",
    )
    after = dict(net)
    for p in plan["payments"]:
        after[p["from_name"]] += p["amount_cents"]
        after[p["to_name"]] -= p["amount_cents"]
    check(set(after.values()) == {0}, "applying the plan brings every balance to 0")

    print("\n== Frontend renders the demo (headless browser)")
    frontend_check(gid)

    print("\n== Summary and CSV export")
    status, summary, _ = call("GET", f"/api/groups/{gid}/summary")
    check(
        summary["total"] == "116095.00" and summary["per_person"] == "23219.00",
        "summary total 116095.00, per person 23219.00",
    )
    check(
        summary["biggest_spender"]["name"] == "Diya" and summary["biggest_spender_paid"] == "44500.00",
        "biggest spender Diya (44500.00)",
    )
    cats = {c["category"]: c["total"] for c in summary["by_category"]}
    check(
        cats == {"food": "19750.00", "travel": "33500.00", "stay": "40000.00", "fun": "20500.00", "other": "2345.00"},
        f"spend by category {cats}",
    )
    status, text, headers = call("GET", f"/api/groups/{gid}/export/balances.csv")
    rows = list(csv.reader(io.StringIO(text)))
    check(
        status == 200 and headers["content-type"].startswith("text/csv") and len(rows) == 6,
        "balances CSV: header + 5 rows",
    )
    check({r[0]: r[5] for r in rows[1:]}["Diya"] == "23922.67", "balances CSV has Diya +23922.67")
    status, text, headers = call("GET", f"/api/groups/{gid}/export/settle-up.csv")
    rows = list(csv.reader(io.StringIO(text)))
    check(status == 200 and [r[4] for r in rows[1:]] == EXPECTED_PLAN, "settle-up CSV equals the plan")
    check("goa-2026-settle-up.csv" in headers["content-disposition"], "settle-up CSV has a download filename")

    print("\n== Record the settle-up payments")
    for p in plan["payments"]:
        status, s, _ = call(
            "POST",
            f"/api/groups/{gid}/settlements",
            {"from_member_id": p["from_member_id"], "to_member_id": p["to_member_id"], "amount": p["amount"]},
        )
        check(status == 201, f"POST settlement: {p['text']}")
    status, settlements, _ = call("GET", f"/api/groups/{gid}/settlements")
    check(status == 200 and len(settlements) == 4, "GET settlements -> 4")
    status, bal, _ = call("GET", f"/api/groups/{gid}/balances")
    check({b["net_cents"] for b in bal["balances"]} == {0}, "after paying, every balance is 0")
    check(call("GET", f"/api/groups/{gid}/settle-up")[1]["payments"] == [], "settle-up plan is now empty")
    status, _, _ = call("DELETE", f"/api/groups/{gid}/settlements/{settlements[0]['id']}")
    check(status == 204, "DELETE a settlement")
    status, bal, _ = call("GET", f"/api/groups/{gid}/balances")
    check(bal["sum_cents"] == 0 and any(b["net_cents"] for b in bal["balances"]), "balances reopen and still sum to 0")

    print("\n== Full CRUD on a new group")
    status, g, _ = call("POST", "/api/groups", {"name": "Check trip", "currency": "eur", "members": ["Ann", "Bob"]})
    check(status == 201 and g["currency"] == "EUR", "POST /api/groups")
    g2 = g["id"]
    ann, bob = g["members"][0]["id"], g["members"][1]["id"]
    status, cy, _ = call("POST", f"/api/groups/{g2}/members", {"name": "Cy"})
    check(status == 201, "POST member")
    cy = cy["id"]
    body = {
        "description": "Dinner",
        "amount": "100",
        "payer_id": ann,
        "date": "2026-03-01",
        "category": "food",
        "split_type": "equal",
        "splits": [{"member_id": ann}, {"member_id": bob}, {"member_id": cy}],
    }
    status, x, _ = call("POST", f"/api/groups/{g2}/expenses", body)
    check(
        status == 201 and [s["share"] for s in x["splits"]] == ["33.34", "33.33", "33.33"],
        "equal split 100/3 -> 33.34/33.33/33.33",
    )
    body_pct = body | {
        "split_type": "percent",
        "splits": [{"member_id": bob, "percent": "60"}, {"member_id": cy, "percent": "40"}],
    }
    status, x, _ = call("PUT", f"/api/groups/{g2}/expenses/{x['id']}", body_pct)
    check(status == 200 and x["split_type"] == "percent", "PUT expense (switch to percent split)")
    net = {b["name"]: b["net_cents"] for b in call("GET", f"/api/groups/{g2}/balances")[1]["balances"]}
    check(net == {"Ann": 10000, "Bob": -6000, "Cy": -4000}, "balances update immediately after edit")
    body_exact = body | {
        "split_type": "exact",
        "amount": "50",
        "payer_id": bob,
        "splits": [{"member_id": ann, "amount": "20"}, {"member_id": cy, "amount": "30"}],
    }
    status, x2, _ = call("POST", f"/api/groups/{g2}/expenses", body_exact)
    check(status == 201, "POST exact expense")
    status, _, _ = call("DELETE", f"/api/groups/{g2}/expenses/{x2['id']}")
    check(status == 204, "DELETE expense")
    net = {b["name"]: b["net_cents"] for b in call("GET", f"/api/groups/{g2}/balances")[1]["balances"]}
    check(net == {"Ann": 10000, "Bob": -6000, "Cy": -4000}, "balances update immediately after delete")

    print("\n== Invalid input")
    bad_cases = [
        ("POST", f"/api/groups/{g2}/expenses", body | {"amount": "0"}, 422, "amount 0"),
        ("POST", f"/api/groups/{g2}/expenses", body | {"amount": "-3"}, 422, "negative amount"),
        (
            "POST",
            f"/api/groups/{g2}/expenses",
            body | {"split_type": "exact", "splits": [{"member_id": ann, "amount": "10"}]},
            422,
            "exact split not adding up",
        ),
        (
            "POST",
            f"/api/groups/{g2}/expenses",
            body_pct | {"splits": [{"member_id": bob, "percent": "60"}]},
            422,
            "percentages not 100",
        ),
        (
            "POST",
            f"/api/groups/{g2}/expenses",
            body
            | {
                "split_type": "exact",
                "splits": [{"member_id": ann, "amount": "0"}, {"member_id": bob, "amount": "100"}],
            },
            422,
            "exact amount of 0",
        ),
        ("POST", f"/api/groups/{g2}/expenses", body | {"payer_id": 99999}, 422, "payer not in group"),
        (
            "POST",
            f"/api/groups/{g2}/expenses",
            body | {"splits": [{"member_id": 99999}]},
            422,
            "participant not in group",
        ),
        ("POST", f"/api/groups/{g2}/expenses", body | {"category": "drinks"}, 422, "unknown category"),
        ("POST", "/api/groups", {"name": ""}, 422, "empty group name"),
        ("POST", f"/api/groups/{g2}/members", {"name": "ann"}, 409, "duplicate member name"),
        ("DELETE", f"/api/groups/{g2}/members/{bob}", None, 409, "remove member used in an expense"),
        (
            "POST",
            f"/api/groups/{g2}/settlements",
            {"from_member_id": ann, "to_member_id": ann, "amount": "5"},
            422,
            "self-payment",
        ),
        ("GET", "/api/groups/99999", None, 404, "unknown group"),
        ("GET", f"/api/groups/{g2}/expenses/99999", None, 404, "unknown expense"),
        ("DELETE", f"/api/groups/{g2}/settlements/99999", None, 404, "unknown settlement"),
    ]
    for method, path, payload, expected, label in bad_cases:
        status, resp, _ = call(method, path, payload)
        detail = resp.get("detail") if isinstance(resp, dict) else resp
        short = detail if isinstance(detail, str) else "; ".join(d["msg"] for d in detail)
        check(status == expected and detail, f"{label} -> {status}: {short}")

    print("\n== Invite, join and 'This is me'")
    status, _, _ = call("GET", f"/api/groups/{gid}", who="friend")
    check(status == 404, "another user cannot open the trip before joining (404)")
    status, joined, _ = call("POST", "/api/groups/join", {"code": demo["invite_code"]}, who="friend")
    check(status == 200 and joined["role"] == "member", "friend joins with the invite code as member")
    status, me, _ = call("POST", f"/api/groups/{gid}/members/{ids['Kabir']}/claim", who="friend")
    check(status == 200 and me["is_me"], "friend claims 'This is me' on Kabir")
    status, body, _ = call("DELETE", f"/api/groups/{gid}", who="friend")
    check(status == 403, f"member cannot delete the trip -> 403: {body['detail']}")
    status, _, _ = call("GET", f"/api/groups/{gid}/balances", who="friend")
    check(status == 200, "member can read balances")

    print("\n== Payment confirmation")

    def net_of(name: str) -> int:
        balances = call("GET", f"/api/groups/{gid}/balances")[1]["balances"]
        return next(b["net_cents"] for b in balances if b["name"] == name)

    kabir_before = net_of("Kabir")
    pay = {"from_member_id": ids["Kabir"], "to_member_id": ids["Diya"], "amount": "100.00"}
    status, claim, _ = call("POST", f"/api/groups/{gid}/settlements", pay, who="friend")
    check(status == 201 and claim["status"] == "pending", "Kabir records 'I paid Diya 100.00' -> pending")
    check(net_of("Kabir") == kabir_before, "a pending payment does not change balances")
    listed = {s["id"]: s for s in call("GET", f"/api/groups/{gid}/settlements")[1]}
    check(listed[claim["id"]]["can_confirm"], "Diya (the receiver) is asked to confirm it")
    status, body, _ = call("POST", f"/api/groups/{gid}/settlements/{claim['id']}/confirm", who="friend")
    check(status == 403, f"Kabir cannot confirm his own payment -> 403: {body['detail']}")
    status, body, _ = call("POST", f"/api/groups/{gid}/settlements/{claim['id']}/reject")
    check(status == 200 and body["status"] == "rejected", "Diya rejects: money not received")
    check(net_of("Kabir") == kabir_before, "a rejected payment does not change balances")
    status, claim, _ = call("POST", f"/api/groups/{gid}/settlements", pay, who="friend")
    status, body, _ = call("POST", f"/api/groups/{gid}/settlements/{claim['id']}/confirm")
    check(status == 200 and body["decided_by"] == "Diya", "Diya confirms the second payment")
    check(net_of("Kabir") == kabir_before + 10000, "a confirmed payment moves Kabir's balance by 100.00")
    status, _, _ = call("DELETE", f"/api/groups/{gid}/settlements/{claim['id']}", who="friend")
    check(status == 403, "Kabir cannot delete a confirmed payment -> 403")

    print("\n== Activity history")
    status, items, _ = call("GET", f"/api/groups/{gid}/activity", who="friend")
    check(status == 200 and items[0]["action"] == "payment_confirmed", "newest activity is the confirmation")
    check(
        items[0]["user_name"] == "Diya" and items[0]["summary"] == "confirmed payment Kabir → Diya 100.00 INR",
        f"activity says who and what: {items[0]['user_name']} {items[0]['summary']}",
    )
    actions = {a["action"] for a in items}
    expected = {"demo_loaded", "joined", "member_claimed", "payment_recorded", "payment_rejected"}
    check(expected <= actions, f"activity has {sorted(expected)}")
    check(items[-1]["action"] == "demo_loaded", "oldest activity is loading the demo")

    print("\n== Remove member and delete group")
    status, dee, _ = call("POST", f"/api/groups/{g2}/members", {"name": "Dee"})
    check(call("DELETE", f"/api/groups/{g2}/members/{dee['id']}")[0] == 204, "DELETE unused member")
    check(call("DELETE", f"/api/groups/{g2}")[0] == 204, "DELETE group")
    check(call("GET", f"/api/groups/{g2}")[0] == 404, "deleted group is gone")

    print("\n== Security headers and login rate limit")
    for path in ("/", f"/api/groups/{gid}"):
        _, _, headers = call("GET", path)
        check(
            headers.get("x-frame-options") == "DENY"
            and headers.get("x-content-type-options") == "nosniff"
            and "default-src 'self'" in headers.get("content-security-policy", ""),
            f"GET {path} has security headers (CSP, nosniff, frame DENY)",
        )
    wrong = {"email": "diya@example.com", "password": "not-the-password"}
    codes = [call("POST", "/api/auth/login", wrong, who=None)[0] for _ in range(12)]
    status, body, headers = call("POST", "/api/auth/login", wrong, who=None)
    check(
        status == 429 and int(headers.get("retry-after", "0")) > 0 and set(codes) <= {401, 429},
        f"repeated wrong logins -> 429 with Retry-After: {body['detail']}",
    )
    check(call("GET", "/api/auth/me")[0] == 200, "existing sessions keep working while logins are limited")


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")  # names and arrows print the same on every console
    print(f"Starting uvicorn app.main:app on port {PORT} with database {DB_FILE.name} ...")
    proc = start_server()
    try:
        run_checks()
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
        print("\nServer stopped.")
        try:
            remove_db_file()
        except SystemExit as exc:  # report, but do not hide the check results
            print(f"Warning: {exc}")
    passed = sum(ok for ok, _ in results)
    print(f"\nREAL CHECK: {passed}/{len(results)} checks passed")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
