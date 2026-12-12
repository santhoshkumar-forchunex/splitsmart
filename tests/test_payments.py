"""Payment confirmation (Level 2 upgrade 3): only the receiver confirms, only confirmed payments count."""

from tests.conftest import expense


def _setup(client, other_client, trip):
    """Asha (owner's member) paid 40.00 for everyone; the second user joins and is Ben."""
    gid, ids = trip["id"], trip["ids"]
    assert client.post(f"/api/groups/{gid}/members/{ids['Asha']}/claim").status_code == 200
    code = trip["group"]["invite_code"]
    assert other_client.post("/api/groups/join", json={"code": code}).status_code == 200
    assert other_client.post(f"/api/groups/{gid}/members/{ids['Ben']}/claim").status_code == 200
    all_ids = [{"member_id": i} for i in ids.values()]
    assert client.post(f"/api/groups/{gid}/expenses", json=expense(ids["Asha"], "40.00", all_ids)).status_code == 201
    return gid, ids


def _net(c, gid, member_id):
    balances = c.get(f"/api/groups/{gid}/balances").json()["balances"]
    return next(b["net_cents"] for b in balances if b["member_id"] == member_id)


def _pay(c, gid, frm, to, amount="10.00"):
    return c.post(f"/api/groups/{gid}/settlements", json={"from_member_id": frm, "to_member_id": to, "amount": amount})


def test_payer_records_pending_and_receiver_confirms(client, other_client, trip):
    gid, ids = _setup(client, other_client, trip)
    assert _net(client, gid, ids["Ben"]) == -1000

    r = _pay(other_client, gid, ids["Ben"], ids["Asha"])  # Ben says "I paid Asha"
    assert r.status_code == 201
    s = r.json()
    assert s["status"] == "pending" and s["recorded_by"] == "Other" and s["decided_by"] is None
    assert s["can_confirm"] is False and s["can_delete"] is True
    assert _net(client, gid, ids["Ben"]) == -1000  # not counted yet
    plan = client.get(f"/api/groups/{gid}/settle-up").json()
    assert any(p["from_member_id"] == ids["Ben"] for p in plan["payments"])

    listed = client.get(f"/api/groups/{gid}/settlements").json()[0]
    assert listed["can_confirm"] is True  # Asha's account sees the confirm button

    # Ben cannot confirm his own claim.
    r = other_client.post(f"/api/groups/{gid}/settlements/{s['id']}/confirm")
    assert r.status_code == 403 and "Asha" in r.json()["detail"]

    r = client.post(f"/api/groups/{gid}/settlements/{s['id']}/confirm")
    assert r.status_code == 200
    assert r.json()["status"] == "confirmed" and r.json()["decided_by"] == "Tester"
    assert r.json()["can_confirm"] is False
    assert _net(client, gid, ids["Ben"]) == 0
    # A decided payment cannot be decided again.
    assert client.post(f"/api/groups/{gid}/settlements/{s['id']}/reject").status_code == 409


def test_receiver_rejects_money_not_received(client, other_client, trip):
    gid, ids = _setup(client, other_client, trip)
    s = _pay(other_client, gid, ids["Ben"], ids["Asha"]).json()
    r = client.post(f"/api/groups/{gid}/settlements/{s['id']}/reject")
    assert r.status_code == 200 and r.json()["status"] == "rejected"
    assert _net(client, gid, ids["Ben"]) == -1000  # still owes
    # The person who recorded it may delete the rejected entry and try again.
    assert other_client.delete(f"/api/groups/{gid}/settlements/{s['id']}").status_code == 204


def test_receiver_recording_is_confirmed_at_once(client, other_client, trip):
    gid, ids = _setup(client, other_client, trip)
    s = _pay(client, gid, ids["Ben"], ids["Asha"]).json()  # Asha records "Ben paid me"
    assert s["status"] == "confirmed" and s["decided_by"] == "Tester"
    assert _net(client, gid, ids["Ben"]) == 0


def test_owner_confirms_for_receiver_without_account(client, other_client, trip):
    gid, ids = _setup(client, other_client, trip)
    # Chen has no account: Ben's payment to Chen waits for the owner.
    s = _pay(other_client, gid, ids["Ben"], ids["Chen"]).json()
    assert s["status"] == "pending"
    assert other_client.post(f"/api/groups/{gid}/settlements/{s['id']}/confirm").status_code == 403
    assert client.post(f"/api/groups/{gid}/settlements/{s['id']}/confirm").json()["status"] == "confirmed"
    # The owner recording a payment to an offline friend is confirmed at once.
    assert _pay(client, gid, ids["Dev"], ids["Chen"]).json()["status"] == "confirmed"


def test_owner_cannot_confirm_for_a_receiver_with_an_account(client, other_client, trip):
    gid, ids = _setup(client, other_client, trip)
    s = _pay(client, gid, ids["Asha"], ids["Ben"]).json()  # owner says "Asha paid Ben"
    assert s["status"] == "pending"
    r = client.post(f"/api/groups/{gid}/settlements/{s['id']}/confirm")
    assert r.status_code == 403 and "Ben" in r.json()["detail"]
    assert other_client.post(f"/api/groups/{gid}/settlements/{s['id']}/confirm").status_code == 200


def test_delete_rules(client, other_client, trip):
    gid, ids = _setup(client, other_client, trip)
    confirmed = _pay(client, gid, ids["Ben"], ids["Asha"], "5.00").json()
    assert confirmed["can_delete"] is True  # owner
    listed = {s["id"]: s for s in other_client.get(f"/api/groups/{gid}/settlements").json()}
    assert listed[confirmed["id"]]["can_delete"] is False
    r = other_client.delete(f"/api/groups/{gid}/settlements/{confirmed['id']}")
    assert r.status_code == 403
    pending = _pay(other_client, gid, ids["Ben"], ids["Asha"], "5.00").json()
    assert other_client.delete(f"/api/groups/{gid}/settlements/{pending['id']}").status_code == 204
    assert client.delete(f"/api/groups/{gid}/settlements/{confirmed['id']}").status_code == 204
    assert client.get(f"/api/groups/{gid}/settlements").json() == []


def test_decide_unknown_or_foreign_payment(client, other_client, trip):
    gid, _ = _setup(client, other_client, trip)
    assert client.post(f"/api/groups/{gid}/settlements/9999/confirm").status_code == 404
    other_trip = other_client.post("/api/groups", json={"name": "Mine", "members": ["X", "Y"]}).json()
    xid, yid = (m["id"] for m in other_trip["members"])
    s = _pay(other_client, other_trip["id"], xid, yid).json()
    # The payment exists, but not in this trip.
    assert client.post(f"/api/groups/{gid}/settlements/{s['id']}/confirm").status_code == 404
    assert client.post(f"/api/groups/{other_trip['id']}/settlements/{s['id']}/confirm").status_code == 404


def test_pending_payments_do_not_count_in_reports(client, other_client, trip):
    gid, ids = _setup(client, other_client, trip)
    _pay(other_client, gid, ids["Ben"], ids["Asha"])
    csv = client.get(f"/api/groups/{gid}/export/balances.csv").text
    ben = next(line for line in csv.splitlines() if line.startswith("Ben"))
    assert ",0.00," in ben  # settlements_sent stays 0.00 until confirmed
