"""Trips, members, expenses, payments, reports and demo: every endpoint, valid and invalid input."""

import csv
import io

import pytest

from tests.conftest import expense


def balances_by_name(client, gid):
    data = client.get(f"/api/groups/{gid}/balances").json()
    assert data["sum_cents"] == 0
    return {b["name"]: b["net_cents"] for b in data["balances"]}


# ---------- meta / frontend ----------


def test_health(client):
    body = client.get("/api/health").json()
    assert body["status"] == "ok" and body["database"] == "ok"  # details in tests/api/test_health_and_logging.py


def test_frontend_is_served(client):
    page = client.get("/")
    assert page.status_code == 200 and "SplitSmart" in page.text
    assert client.get("/static/app.js").status_code == 200
    assert client.get("/static/styles.css").status_code == 200


# ---------- groups ----------


def test_create_and_get_group(client):
    r = client.post("/api/groups", json={"name": "  Ladakh  ", "currency": "usd", "members": ["Ann", " Bob "]})
    assert r.status_code == 201
    g = r.json()
    assert g["name"] == "Ladakh" and g["currency"] == "USD" and not g["is_demo"]
    assert [m["name"] for m in g["members"]] == ["Ann", "Bob"]
    assert client.get(f"/api/groups/{g['id']}").json() == g


def test_create_group_defaults_to_inr_without_members(client):
    g = client.post("/api/groups", json={"name": "Solo"}).json()
    assert g["currency"] == "INR" and g["members"] == []


def test_list_groups_with_counts(client, trip):
    client.post(
        f"/api/groups/{trip['id']}/expenses",
        json=expense(trip["ids"]["Asha"], "10", [{"member_id": trip["ids"]["Ben"]}]),
    )
    client.post("/api/groups", json={"name": "Second"})
    groups = client.get("/api/groups").json()
    assert [g["name"] for g in groups] == ["Second", "Test trip"]  # newest first
    assert groups[1]["member_count"] == 4 and groups[1]["expense_count"] == 1


@pytest.mark.parametrize(
    "body",
    [
        {"name": ""},
        {"name": "   "},
        {"name": "x" * 101},
        {"name": "Trip", "currency": "EURO"},
        {"name": "Trip", "currency": "E1R"},
        {"name": "Trip", "members": [""]},
        {"name": "Trip", "unexpected": 1},
        {},
    ],
)
def test_create_group_invalid(client, body):
    r = client.post("/api/groups", json=body)
    assert r.status_code == 422
    assert isinstance(r.json()["detail"], list)


def test_create_group_duplicate_members(client):
    r = client.post("/api/groups", json={"name": "Trip", "members": ["Ann", "ann"]})
    assert r.status_code == 409 and "already" in r.json()["detail"]


def test_group_not_found(client):
    for method, path in [
        ("GET", "/api/groups/999"),
        ("DELETE", "/api/groups/999"),
        ("GET", "/api/groups/999/expenses"),
        ("GET", "/api/groups/999/balances"),
        ("GET", "/api/groups/999/settle-up"),
        ("GET", "/api/groups/999/summary"),
        ("GET", "/api/groups/999/settlements"),
        ("GET", "/api/groups/999/export/balances.csv"),
        ("GET", "/api/groups/999/export/settle-up.csv"),
        ("DELETE", "/api/groups/999/members/1"),
    ]:
        r = client.request(method, path)
        assert r.status_code == 404, path
        assert r.json()["detail"] == "Group 999 not found."
    assert client.post("/api/groups/999/members", json={"name": "X"}).status_code == 404
    assert client.post("/api/groups/999/expenses", json=expense(1, "1", [{"member_id": 1}])).status_code == 404
    assert (
        client.post(
            "/api/groups/999/settlements", json={"from_member_id": 1, "to_member_id": 2, "amount": "1"}
        ).status_code
        == 404
    )


def test_non_integer_group_id_is_422(client):
    assert client.get("/api/groups/abc").status_code == 422


def test_delete_group_removes_everything(client, trip):
    gid, ids = trip["id"], trip["ids"]
    client.post(f"/api/groups/{gid}/expenses", json=expense(ids["Asha"], "40", [{"member_id": ids["Ben"]}]))
    client.post(
        f"/api/groups/{gid}/settlements",
        json={"from_member_id": ids["Ben"], "to_member_id": ids["Asha"], "amount": "10"},
    )
    assert client.delete(f"/api/groups/{gid}").status_code == 204
    assert client.get(f"/api/groups/{gid}").status_code == 404
    assert client.get("/api/groups").json() == []


def test_group_ids_are_not_reused(client):
    first = client.post("/api/groups", json={"name": "A"}).json()["id"]
    client.delete(f"/api/groups/{first}")
    assert client.post("/api/groups", json={"name": "B"}).json()["id"] != first


# ---------- members ----------


def test_add_member(client, trip):
    r = client.post(f"/api/groups/{trip['id']}/members", json={"name": " Eve "})
    assert r.status_code == 201 and r.json()["name"] == "Eve"
    names = [m["name"] for m in client.get(f"/api/groups/{trip['id']}").json()["members"]]
    assert names == ["Asha", "Ben", "Chen", "Dev", "Eve"]


def test_add_member_duplicate_is_conflict(client, trip):
    r = client.post(f"/api/groups/{trip['id']}/members", json={"name": "asha"})
    assert r.status_code == 409
    assert r.json()["detail"] == "A member named 'asha' is already in this group."


@pytest.mark.parametrize("body", [{"name": ""}, {"name": "x" * 51}, {}, {"name": 5}])
def test_add_member_invalid(client, trip, body):
    assert client.post(f"/api/groups/{trip['id']}/members", json=body).status_code == 422


def test_add_member_race_returns_409_not_500(client, trip, monkeypatch):
    # Simulate two simultaneous requests: the pre-check passes, the DB unique constraint fires.
    import app.routes.groups as groups_module

    monkeypatch.setattr(groups_module, "_check_unique_names", lambda existing, new: None)
    r = client.post(f"/api/groups/{trip['id']}/members", json={"name": "Asha"})
    assert r.status_code == 409 and "already in this group" in r.json()["detail"]
    assert client.post(f"/api/groups/{trip['id']}/members", json={"name": "Eve"}).status_code == 201


def test_remove_member(client, trip):
    r = client.delete(f"/api/groups/{trip['id']}/members/{trip['ids']['Dev']}")
    assert r.status_code == 204
    assert len(client.get(f"/api/groups/{trip['id']}").json()["members"]) == 3


def test_remove_unknown_member(client, trip):
    assert client.delete(f"/api/groups/{trip['id']}/members/999").status_code == 404
    other = client.post("/api/groups", json={"name": "Other", "members": ["Zed"]}).json()
    zed = other["members"][0]["id"]
    assert client.delete(f"/api/groups/{trip['id']}/members/{zed}").status_code == 404


def test_remove_member_used_in_expense_or_settlement(client, trip):
    gid, ids = trip["id"], trip["ids"]
    client.post(f"/api/groups/{gid}/expenses", json=expense(ids["Asha"], "30", [{"member_id": ids["Ben"]}]))
    client.post(
        f"/api/groups/{gid}/settlements",
        json={"from_member_id": ids["Chen"], "to_member_id": ids["Dev"], "amount": "5"},
    )
    for name in ("Asha", "Ben", "Chen", "Dev"):  # payer, participant, settlement from, settlement to
        r = client.delete(f"/api/groups/{gid}/members/{ids[name]}")
        assert r.status_code == 409, name
        assert "cannot be removed" in r.json()["detail"]


# ---------- expenses ----------


def test_create_equal_expense(client, trip):
    gid, ids = trip["id"], trip["ids"]
    body = expense(
        ids["Asha"],
        "100",
        [{"member_id": ids["Asha"]}, {"member_id": ids["Ben"]}, {"member_id": ids["Chen"]}],
        description="Dinner",
        category="food",
    )
    r = client.post(f"/api/groups/{gid}/expenses", json=body)
    assert r.status_code == 201
    x = r.json()
    assert x["amount_cents"] == 10000 and x["amount"] == "100.00"
    assert x["payer_name"] == "Asha" and x["split_type"] == "equal"
    assert [(s["member_name"], s["share_cents"]) for s in x["splits"]] == [
        ("Asha", 3334),
        ("Ben", 3333),
        ("Chen", 3333),
    ]
    assert balances_by_name(client, gid) == {"Asha": 6666, "Ben": -3333, "Chen": -3333, "Dev": 0}


def test_create_exact_expense(client, trip):
    gid, ids = trip["id"], trip["ids"]
    body = expense(
        ids["Ben"],
        75.5,
        [{"member_id": ids["Asha"], "amount": "50.5"}, {"member_id": ids["Dev"], "amount": 25}],
        split_type="exact",
        category="travel",
    )
    x = client.post(f"/api/groups/{gid}/expenses", json=body).json()
    assert [(s["member_name"], s["share"]) for s in x["splits"]] == [("Asha", "50.50"), ("Dev", "25.00")]
    assert balances_by_name(client, gid) == {"Asha": -5050, "Ben": 7550, "Chen": 0, "Dev": -2500}


def test_create_percent_expense(client, trip):
    gid, ids = trip["id"], trip["ids"]
    body = expense(
        ids["Chen"],
        "200",
        [{"member_id": ids["Asha"], "percent": "25"}, {"member_id": ids["Chen"], "percent": 75}],
        split_type="percent",
        category="stay",
    )
    x = client.post(f"/api/groups/{gid}/expenses", json=body).json()
    assert [(s["member_name"], s["share_cents"], s["percent"]) for s in x["splits"]] == [
        ("Asha", 5000, "25.00"),
        ("Chen", 15000, "75.00"),
    ]


def test_expense_date_defaults_to_today(client, trip):
    import datetime

    body = expense(trip["ids"]["Asha"], "10", [{"member_id": trip["ids"]["Ben"]}])
    del body["date"]
    x = client.post(f"/api/groups/{trip['id']}/expenses", json=body).json()
    assert x["date"] == datetime.date.today().isoformat()


def test_list_and_get_expenses(client, trip):
    gid, ids = trip["id"], trip["ids"]
    a = client.post(
        f"/api/groups/{gid}/expenses", json=expense(ids["Asha"], "10", [{"member_id": ids["Ben"]}], date="2026-01-01")
    ).json()
    b = client.post(
        f"/api/groups/{gid}/expenses", json=expense(ids["Asha"], "20", [{"member_id": ids["Ben"]}], date="2026-01-05")
    ).json()
    listed = client.get(f"/api/groups/{gid}/expenses").json()
    assert [x["id"] for x in listed] == [b["id"], a["id"]]  # newest date first
    assert client.get(f"/api/groups/{gid}/expenses/{a['id']}").json() == a


def test_get_expense_not_found_or_wrong_group(client, trip):
    gid, ids = trip["id"], trip["ids"]
    x = client.post(f"/api/groups/{gid}/expenses", json=expense(ids["Asha"], "10", [{"member_id": ids["Ben"]}])).json()
    other = client.post("/api/groups", json={"name": "Other"}).json()["id"]
    assert client.get(f"/api/groups/{gid}/expenses/999").status_code == 404
    assert client.get(f"/api/groups/{other}/expenses/{x['id']}").status_code == 404
    assert (
        client.put(
            f"/api/groups/{gid}/expenses/999", json=expense(ids["Asha"], "1", [{"member_id": ids["Ben"]}])
        ).status_code
        == 404
    )
    assert client.delete(f"/api/groups/{gid}/expenses/999").status_code == 404
    assert client.delete(f"/api/groups/{other}/expenses/{x['id']}").status_code == 404


def test_edit_expense_updates_balances(client, trip):
    gid, ids = trip["id"], trip["ids"]
    x = client.post(
        f"/api/groups/{gid}/expenses",
        json=expense(ids["Asha"], "90", [{"member_id": m} for m in (ids["Asha"], ids["Ben"], ids["Chen"])]),
    ).json()
    assert balances_by_name(client, gid)["Asha"] == 6000
    # Change payer, amount, split type and participants (including the same member again).
    body = expense(
        ids["Dev"],
        "50",
        [{"member_id": ids["Asha"], "amount": "20"}, {"member_id": ids["Dev"], "amount": "30"}],
        split_type="exact",
        description="Edited",
        category="fun",
    )
    r = client.put(f"/api/groups/{gid}/expenses/{x['id']}", json=body)
    assert r.status_code == 200
    updated = r.json()
    assert updated["description"] == "Edited" and updated["payer_name"] == "Dev" and updated["category"] == "fun"
    assert len(updated["splits"]) == 2
    assert balances_by_name(client, gid) == {"Asha": -2000, "Ben": 0, "Chen": 0, "Dev": 2000}


def test_edit_expense_invalid_keeps_old_version(client, trip):
    gid, ids = trip["id"], trip["ids"]
    x = client.post(f"/api/groups/{gid}/expenses", json=expense(ids["Asha"], "10", [{"member_id": ids["Ben"]}])).json()
    bad = expense(ids["Asha"], "10", [{"member_id": ids["Ben"], "percent": "50"}], split_type="percent")
    assert client.put(f"/api/groups/{gid}/expenses/{x['id']}", json=bad).status_code == 422
    assert client.get(f"/api/groups/{gid}/expenses/{x['id']}").json() == x


def test_delete_expense_updates_balances(client, trip):
    gid, ids = trip["id"], trip["ids"]
    x = client.post(f"/api/groups/{gid}/expenses", json=expense(ids["Asha"], "10", [{"member_id": ids["Ben"]}])).json()
    assert client.delete(f"/api/groups/{gid}/expenses/{x['id']}").status_code == 204
    assert set(balances_by_name(client, gid).values()) == {0}
    assert client.get(f"/api/groups/{gid}/expenses").json() == []


@pytest.mark.parametrize(
    ("change", "fragment"),
    [
        ({"amount": "0"}, "greater than 0"),
        ({"amount": "-5"}, "greater than 0"),
        ({"amount": "10.001"}, "decimal places"),
        ({"amount": "abc"}, "valid decimal"),
        ({"amount": "100000000"}, "less than"),
        ({"description": ""}, "at least 1"),
        ({"category": "drinks"}, "food"),
        ({"split_type": "shares"}, "equal"),
        ({"date": "2026-02-30"}, "date"),
        ({"splits": []}, "at least 1"),
        ({"payer_id": "x"}, "integer"),
        ({"extra": 1}, "Extra inputs"),
    ],
)
def test_create_expense_schema_errors(client, trip, change, fragment):
    body = expense(trip["ids"]["Asha"], "10", [{"member_id": trip["ids"]["Ben"]}])
    body.update(change)
    r = client.post(f"/api/groups/{trip['id']}/expenses", json=body)
    assert r.status_code == 422
    assert fragment.lower() in str(r.json()["detail"]).lower()


def test_create_expense_business_rule_errors(client, trip):
    gid, ids = trip["id"], trip["ids"]
    outsider = client.post("/api/groups", json={"name": "Other", "members": ["Zed"]}).json()["members"][0]["id"]
    cases = [
        (expense(outsider, "10", [{"member_id": ids["Ben"]}]), "Payer"),
        (expense(ids["Asha"], "10", [{"member_id": outsider}]), "not members of this group"),
        (expense(ids["Asha"], "10", [{"member_id": ids["Ben"]}, {"member_id": ids["Ben"]}]), "only once"),
        (
            expense(
                ids["Asha"],
                "10",
                [{"member_id": ids["Ben"], "amount": "4"}, {"member_id": ids["Chen"], "amount": "5"}],
                split_type="exact",
            ),
            "add up to 9.00 but the expense total is 10.00",
        ),
        (expense(ids["Asha"], "10", [{"member_id": ids["Ben"]}], split_type="exact"), "enter an amount for Ben"),
        (
            expense(
                ids["Asha"],
                "10",
                [{"member_id": ids["Ben"], "percent": "60"}, {"member_id": ids["Chen"], "percent": "30"}],
                split_type="percent",
            ),
            "must add up to 100",
        ),
        (
            expense(ids["Asha"], "10", [{"member_id": ids["Ben"], "percent": "101"}], split_type="percent"),
            "less than or equal to 100",
        ),
        (expense(ids["Asha"], "10", [{"member_id": ids["Ben"], "amount": "-1"}], split_type="exact"), "greater than 0"),
        (
            expense(
                ids["Asha"],
                "10",
                [{"member_id": ids["Ben"], "amount": "0"}, {"member_id": ids["Chen"], "amount": "10"}],
                split_type="exact",
            ),
            "greater than 0",
        ),
        (
            expense(
                ids["Asha"],
                "10",
                [{"member_id": ids["Ben"], "percent": "0"}, {"member_id": ids["Chen"], "percent": "100"}],
                split_type="percent",
            ),
            "greater than 0",
        ),
    ]
    for body, fragment in cases:
        r = client.post(f"/api/groups/{gid}/expenses", json=body)
        assert r.status_code == 422, body
        assert fragment in str(r.json()["detail"]), (fragment, r.json())
    assert client.get(f"/api/groups/{gid}/expenses").json() == []


def test_exact_split_accepts_one_cent_rounding(client, trip):
    gid, ids = trip["id"], trip["ids"]
    splits = [{"member_id": ids[n], "amount": "33.33"} for n in ("Asha", "Ben", "Chen")]
    x = client.post(f"/api/groups/{gid}/expenses", json=expense(ids["Dev"], "100", splits, split_type="exact"))
    assert x.status_code == 201
    assert sum(s["share_cents"] for s in x.json()["splits"]) == 10000


# ---------- balances, settle-up, settlements ----------


def test_balances_statuses(client, trip):
    gid, ids = trip["id"], trip["ids"]
    client.post(
        f"/api/groups/{gid}/expenses",
        json=expense(ids["Asha"], "20", [{"member_id": ids["Asha"]}, {"member_id": ids["Ben"]}]),
    )
    data = client.get(f"/api/groups/{gid}/balances").json()
    rows = {b["name"]: b for b in data["balances"]}
    assert data["currency"] == "EUR" and data["sum_cents"] == 0
    assert rows["Asha"]["status"] == "gets back" and rows["Asha"]["net"] == "10.00"
    assert rows["Asha"]["paid_cents"] == 2000 and rows["Asha"]["owed_cents"] == 1000
    assert rows["Ben"]["status"] == "owes" and rows["Ben"]["net"] == "-10.00"
    assert rows["Chen"]["status"] == "settled"


def test_settle_up_text_and_full_settlement(client, trip):
    gid, ids = trip["id"], trip["ids"]
    everyone = [{"member_id": i} for i in ids.values()]
    client.post(f"/api/groups/{gid}/expenses", json=expense(ids["Asha"], "1000", everyone))
    client.post(f"/api/groups/{gid}/expenses", json=expense(ids["Ben"], "200", everyone))
    plan = client.get(f"/api/groups/{gid}/settle-up").json()
    # Asha +700, Ben -100, Chen -300, Dev -300.
    assert plan["payment_count"] == 3 and plan["currency"] == "EUR"
    assert [p["text"] for p in plan["payments"]] == [
        "Chen pays Asha 300.00",
        "Dev pays Asha 300.00",
        "Ben pays Asha 100.00",
    ]
    for p in plan["payments"]:
        r = client.post(
            f"/api/groups/{gid}/settlements",
            json={"from_member_id": p["from_member_id"], "to_member_id": p["to_member_id"], "amount": p["amount"]},
        )
        assert r.status_code == 201
    assert set(balances_by_name(client, gid).values()) == {0}
    assert client.get(f"/api/groups/{gid}/settle-up").json()["payments"] == []


def test_circular_debts_from_real_expenses(client):
    g = client.post("/api/groups", json={"name": "Circle", "members": ["A", "B", "C"]}).json()
    gid = g["id"]
    m = {x["name"]: x["id"] for x in g["members"]}
    # B pays 30 for A, C pays 30 for B, A pays 30 for C: A owes B, B owes C, C owes A.
    for payer, owes in (("B", "A"), ("C", "B"), ("A", "C")):
        client.post(f"/api/groups/{gid}/expenses", json=expense(m[payer], "30", [{"member_id": m[owes]}]))
    assert set(balances_by_name(client, gid).values()) == {0}
    assert client.get(f"/api/groups/{gid}/settle-up").json()["payments"] == []
    # Unequal circle: B pays 100 for A, C pays 50 for B, A pays 30 for C -> A -70, B +50, C +20.
    for payer, owes, amount in (("B", "A", "100"), ("C", "B", "50"), ("A", "C", "30")):
        client.post(f"/api/groups/{gid}/expenses", json=expense(m[payer], amount, [{"member_id": m[owes]}]))
    assert balances_by_name(client, gid) == {"A": -7000, "B": 5000, "C": 2000}
    plan = client.get(f"/api/groups/{gid}/settle-up").json()
    assert [p["text"] for p in plan["payments"]] == ["A pays B 50.00", "A pays C 20.00"]


def test_settle_up_exact_method_reported(client):
    g = client.post("/api/groups", json={"name": "Exact", "members": ["A", "B", "C", "D", "E"]}).json()
    gid = g["id"]
    m = {x["name"]: x["id"] for x in g["members"]}
    # A +60, B +40, C +30, D -70, E -60.
    client.post(f"/api/groups/{gid}/expenses", json=expense(m["A"], "60", [{"member_id": m["E"]}]))
    client.post(f"/api/groups/{gid}/expenses", json=expense(m["B"], "40", [{"member_id": m["D"]}]))
    client.post(f"/api/groups/{gid}/expenses", json=expense(m["C"], "30", [{"member_id": m["D"]}]))
    assert balances_by_name(client, gid) == {"A": 6000, "B": 4000, "C": 3000, "D": -7000, "E": -6000}
    plan = client.get(f"/api/groups/{gid}/settle-up").json()
    assert plan["method"] == "exact"
    assert plan["payment_count"] == 3 and plan["greedy_payment_count"] == 4 and plan["exact_payment_count"] == 3


def test_settlement_crud_and_balances(client, trip):
    gid, ids = trip["id"], trip["ids"]
    client.post(f"/api/groups/{gid}/expenses", json=expense(ids["Asha"], "50", [{"member_id": ids["Ben"]}]))
    r = client.post(
        f"/api/groups/{gid}/settlements",
        json={
            "from_member_id": ids["Ben"],
            "to_member_id": ids["Asha"],
            "amount": "20",
            "note": "cash",
            "date": "2026-01-15",
        },
    )
    assert r.status_code == 201
    s = r.json()
    assert s["from_name"] == "Ben" and s["to_name"] == "Asha" and s["amount"] == "20.00" and s["note"] == "cash"
    assert balances_by_name(client, gid) == {"Asha": 3000, "Ben": -3000, "Chen": 0, "Dev": 0}
    b = client.get(f"/api/groups/{gid}/balances").json()["balances"]
    assert {x["name"]: x["settlements_sent_cents"] for x in b}["Ben"] == 2000
    assert client.get(f"/api/groups/{gid}/settlements").json() == [s]
    assert client.delete(f"/api/groups/{gid}/settlements/{s['id']}").status_code == 204
    assert balances_by_name(client, gid)["Ben"] == -5000
    assert client.delete(f"/api/groups/{gid}/settlements/{s['id']}").status_code == 404


def test_settlement_invalid(client, trip):
    gid, ids = trip["id"], trip["ids"]
    outsider = client.post("/api/groups", json={"name": "Other", "members": ["Zed"]}).json()["members"][0]["id"]
    base = {"from_member_id": ids["Ben"], "to_member_id": ids["Asha"], "amount": "5"}
    for change, status, fragment in [
        ({"to_member_id": ids["Ben"]}, 422, "cannot pay themselves"),
        ({"from_member_id": outsider}, 422, "Payer"),
        ({"to_member_id": 999}, 422, "Receiver"),
        ({"amount": "0"}, 422, "greater than 0"),
        ({"amount": "1.234"}, 422, "decimal places"),
        ({"note": "x" * 201}, 422, "at most 200"),
    ]:
        r = client.post(f"/api/groups/{gid}/settlements", json=base | change)
        assert r.status_code == status, change
        assert fragment in str(r.json()["detail"]), (change, r.json())


def test_settlement_in_other_group_not_found(client, trip):
    gid, ids = trip["id"], trip["ids"]
    s = client.post(
        f"/api/groups/{gid}/settlements",
        json={"from_member_id": ids["Ben"], "to_member_id": ids["Asha"], "amount": "5"},
    ).json()
    other = client.post("/api/groups", json={"name": "Other"}).json()["id"]
    assert client.delete(f"/api/groups/{other}/settlements/{s['id']}").status_code == 404


# ---------- summary ----------


def test_summary(client, trip):
    gid, ids = trip["id"], trip["ids"]
    everyone = [{"member_id": i} for i in ids.values()]
    client.post(f"/api/groups/{gid}/expenses", json=expense(ids["Ben"], "100", everyone, category="food"))
    client.post(f"/api/groups/{gid}/expenses", json=expense(ids["Chen"], "100.01", everyone, category="travel"))
    client.post(f"/api/groups/{gid}/expenses", json=expense(ids["Asha"], "50", everyone, category="food"))
    s = client.get(f"/api/groups/{gid}/summary").json()
    assert s["total_cents"] == 25001 and s["total"] == "250.01"
    assert s["member_count"] == 4 and s["per_person_cents"] == 6250  # 62.5025 rounds to 62.50
    assert s["expense_count"] == 3
    assert {c["category"]: c["total_cents"] for c in s["by_category"]} == {
        "food": 15000,
        "travel": 10001,
        "stay": 0,
        "fun": 0,
        "other": 0,
    }
    assert s["biggest_spender"]["name"] == "Chen" and s["biggest_spender_paid"] == "100.01"


def test_summary_tie_and_empty(client, trip):
    gid, ids = trip["id"], trip["ids"]
    empty = client.get(f"/api/groups/{gid}/summary").json()
    assert empty["total_cents"] == 0 and empty["biggest_spender"] is None and empty["per_person_cents"] == 0
    client.post(f"/api/groups/{gid}/expenses", json=expense(ids["Dev"], "10", [{"member_id": ids["Asha"]}]))
    client.post(f"/api/groups/{gid}/expenses", json=expense(ids["Ben"], "10", [{"member_id": ids["Asha"]}]))
    assert client.get(f"/api/groups/{gid}/summary").json()["biggest_spender"]["name"] == "Ben"  # alphabetical tie-break


def test_summary_group_without_members(client):
    gid = client.post("/api/groups", json={"name": "Nobody"}).json()["id"]
    s = client.get(f"/api/groups/{gid}/summary").json()
    assert s["member_count"] == 0 and s["per_person_cents"] == 0


# ---------- exports ----------


def read_csv(response):
    return list(csv.reader(io.StringIO(response.text)))


def test_export_balances_csv(client, trip):
    gid, ids = trip["id"], trip["ids"]
    client.post(f"/api/groups/{gid}/expenses", json=expense(ids["Asha"], "30", [{"member_id": ids["Ben"]}]))
    r = client.get(f"/api/groups/{gid}/export/balances.csv")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/csv")
    assert 'filename="test-trip-balances.csv"' in r.headers["content-disposition"]
    rows = read_csv(r)
    assert rows[0] == [
        "member",
        "paid",
        "share_of_expenses",
        "settlements_sent",
        "settlements_received",
        "net_balance",
        "status",
        "currency",
    ]
    assert rows[1] == ["Asha", "30.00", "0.00", "0.00", "0.00", "30.00", "gets back", "EUR"]
    assert rows[2][5] == "-30.00" and rows[2][6] == "owes"
    assert len(rows) == 5


def test_export_settle_up_csv(client, trip):
    gid, ids = trip["id"], trip["ids"]
    client.post(f"/api/groups/{gid}/expenses", json=expense(ids["Asha"], "30", [{"member_id": ids["Ben"]}]))
    r = client.get(f"/api/groups/{gid}/export/settle-up.csv")
    assert 'filename="test-trip-settle-up.csv"' in r.headers["content-disposition"]
    assert read_csv(r) == [
        ["from", "to", "amount", "currency", "instruction"],
        ["Ben", "Asha", "30.00", "EUR", "Ben pays Asha 30.00"],
    ]


def test_export_csv_neutralises_formulas(client):
    g = client.post(
        "/api/groups", json={"name": "Evil", "members": ['=HYPERLINK("http://x")', "+Bob", "@Cy", "-Dee", "Ed"]}
    ).json()
    gid = g["id"]
    m = [x["id"] for x in g["members"]]
    client.post(f"/api/groups/{gid}/expenses", json=expense(m[4], "40", [{"member_id": i} for i in m[:4]]))
    balance_rows = read_csv(client.get(f"/api/groups/{gid}/export/balances.csv"))
    assert [r[0] for r in balance_rows[1:]] == ['\'=HYPERLINK("http://x")', "'+Bob", "'@Cy", "'-Dee", "Ed"]
    assert balance_rows[1][5] == "-10.00"  # numbers are left alone
    plan_rows = read_csv(client.get(f"/api/groups/{gid}/export/settle-up.csv"))
    assert all(r[0].startswith("'") and r[4].startswith("'") for r in plan_rows[1:])
    assert all(r[1] == "Ed" for r in plan_rows[1:])


def test_export_settle_up_csv_when_settled(client, trip):
    rows = read_csv(client.get(f"/api/groups/{trip['id']}/export/settle-up.csv"))
    assert rows == [["from", "to", "amount", "currency", "instruction"]]


# ---------- demo data ----------

DEMO_NET = {"Aarav": 456766, "Diya": 2392267, "Kabir": -751040, "Meera": -1057290, "Rohan": -1040703}


def test_demo_seed(client):
    r = client.post("/api/demo")
    assert r.status_code == 201
    g = r.json()
    assert g["name"] == "Goa 2026" and g["currency"] == "INR" and g["is_demo"]
    assert [m["name"] for m in g["members"]] == ["Aarav", "Diya", "Kabir", "Meera", "Rohan"]
    expenses = client.get(f"/api/groups/{g['id']}/expenses").json()
    assert len(expenses) == 12
    assert {x["split_type"] for x in expenses} == {"equal", "exact", "percent"}
    assert {x["category"] for x in expenses} == {"food", "travel", "stay", "fun", "other"}
    assert balances_by_name(client, g["id"]) == DEMO_NET  # hand-calculated, see docs/ARCHITECTURE.md


def test_demo_settle_up_matches_hand_calculation(client):
    gid = client.post("/api/demo").json()["id"]
    plan = client.get(f"/api/groups/{gid}/settle-up").json()
    assert [p["text"] for p in plan["payments"]] == [
        "Meera pays Diya 10572.90",
        "Rohan pays Diya 10407.03",
        "Kabir pays Aarav 4567.66",
        "Kabir pays Diya 2942.74",
    ]
    assert plan["payment_count"] == 4 and plan["exact_payment_count"] == 4  # n-1, provably minimal
    summary = client.get(f"/api/groups/{gid}/summary").json()
    assert summary["total"] == "116095.00" and summary["per_person"] == "23219.00"
    assert summary["biggest_spender"]["name"] == "Diya"


def test_demo_reseed_replaces_only_demo_group(client):
    own = client.post("/api/groups", json={"name": "Goa 2026", "members": ["Me"]}).json()
    first = client.post("/api/demo").json()
    second = client.post("/api/demo").json()
    assert first["id"] != second["id"]
    groups = client.get("/api/groups").json()
    assert sorted(g["id"] for g in groups) == sorted([own["id"], second["id"]])
    assert client.get(f"/api/groups/{first['id']}").status_code == 404


def test_read_endpoints_use_a_constant_number_of_queries(client):
    """No N+1: the query count must not grow with the number of expenses."""
    from sqlalchemy import event

    gid = client.post("/api/demo").json()["id"]
    counter = {"n": 0}

    def count(*_args, **_kwargs):
        counter["n"] += 1

    def queries(path):
        counter["n"] = 0
        assert client.get(path).status_code == 200
        return counter["n"]

    event.listen(client.engine, "before_cursor_execute", count)
    try:
        paths = [f"/api/groups/{gid}/{p}" for p in ("balances", "settle-up", "summary", "expenses")]
        before = {p: queries(p) for p in paths}
        m = client.get(f"/api/groups/{gid}").json()["members"]
        for i in range(10):
            body = expense(m[i % 5]["id"], "10", [{"member_id": x["id"]} for x in m])
            assert client.post(f"/api/groups/{gid}/expenses", json=body).status_code == 201
        after = {p: queries(p) for p in paths}
    finally:
        event.remove(client.engine, "before_cursor_execute", count)
    assert after == before, (before, after)
    assert max(after.values()) <= 8, after  # 5 data queries + session and access lookups


def test_payment_and_history_reads_use_a_constant_number_of_queries(client, other_client, trip):
    """Payments (with recorder/decider names), the history and the trip itself
    must not run more queries as they grow (no N+1)."""
    from sqlalchemy import event

    gid, ids = trip["id"], trip["ids"]
    client.post(f"/api/groups/{gid}/members/{ids['Asha']}/claim")
    other_client.post("/api/groups/join", json={"code": trip["group"]["invite_code"]})
    other_client.post(f"/api/groups/{gid}/members/{ids['Ben']}/claim")
    counter = {"n": 0}

    def count(*_args, **_kwargs):
        counter["n"] += 1

    def queries(path):
        counter["n"] = 0
        assert client.get(path).status_code == 200
        return counter["n"]

    def add_payments(n):
        for i in range(n):
            payer = other_client if i % 2 else client  # two different recorders
            frm = ids["Ben"] if i % 2 else ids["Chen"]
            s = payer.post(
                f"/api/groups/{gid}/settlements",
                json={"from_member_id": frm, "to_member_id": ids["Asha"], "amount": "1.00"},
            ).json()
            if s["status"] == "pending":
                client.post(f"/api/groups/{gid}/settlements/{s['id']}/confirm")

    paths = [f"/api/groups/{gid}{p}" for p in ("", "/settlements", "/activity", "/balances", "/settle-up")]
    add_payments(2)
    event.listen(client.engine, "before_cursor_execute", count)
    try:
        before = {p: queries(p) for p in paths}
        event.remove(client.engine, "before_cursor_execute", count)
        add_payments(12)
        event.listen(client.engine, "before_cursor_execute", count)
        after = {p: queries(p) for p in paths}
    finally:
        event.remove(client.engine, "before_cursor_execute", count)
    assert after == before, (before, after)
    assert max(after.values()) <= 8, after
    # The history only needs the access row, not the whole trip: session + access + activity.
    assert after[f"/api/groups/{gid}/activity"] <= 3, after
