"""Activity history (Level 2 upgrade 4): every change is recorded with who and what."""

from app.services.activity import MAX_SUMMARY
from tests.conftest import expense


def _activity(c, gid, **params):
    r = c.get(f"/api/groups/{gid}/activity", params=params)
    assert r.status_code == 200, r.text
    return r.json()


def test_every_change_is_recorded(client, other_client, trip):
    gid, ids = trip["id"], trip["ids"]
    code = trip["group"]["invite_code"]
    client.post(f"/api/groups/{gid}/members/{ids['Asha']}/claim")
    other_client.post("/api/groups/join", json={"code": code})
    other_client.post(f"/api/groups/{gid}/members/{ids['Ben']}/claim")
    eid = client.post(
        f"/api/groups/{gid}/expenses",
        json=expense(ids["Asha"], "40.00", [{"member_id": i} for i in ids.values()], description="Dinner"),
    ).json()["id"]
    client.put(
        f"/api/groups/{gid}/expenses/{eid}",
        json=expense(ids["Asha"], "44.00", [{"member_id": i} for i in ids.values()], description="Dinner"),
    )
    s = other_client.post(
        f"/api/groups/{gid}/settlements",
        json={"from_member_id": ids["Ben"], "to_member_id": ids["Asha"], "amount": "11.00"},
    ).json()
    client.post(f"/api/groups/{gid}/settlements/{s['id']}/reject")
    other_client.delete(f"/api/groups/{gid}/settlements/{s['id']}")
    eve = client.post(f"/api/groups/{gid}/members", json={"name": "Eve"}).json()
    client.delete(f"/api/groups/{gid}/members/{eve['id']}")
    client.post(f"/api/groups/{gid}/invite")
    other_client.delete(f"/api/groups/{gid}/members/{ids['Ben']}/claim")
    client.delete(f"/api/groups/{gid}/expenses/{eid}")

    items = _activity(client, gid)
    actions = [a["action"] for a in reversed(items)]  # oldest first
    assert actions == [
        "trip_created",
        "member_claimed",
        "joined",
        "member_claimed",
        "expense_added",
        "expense_edited",
        "payment_recorded",
        "payment_rejected",
        "payment_deleted",
        "member_added",
        "member_removed",
        "invite_changed",
        "member_unclaimed",
        "expense_deleted",
    ]
    by_action = {a["action"]: a for a in items}
    assert by_action["trip_created"]["summary"] == "created the trip with 4 members: Asha, Ben, Chen, Dev"
    assert by_action["expense_added"]["summary"] == "added 'Dinner' 40.00 EUR, paid by Asha"
    assert by_action["expense_edited"]["summary"] == (
        "edited 'Dinner' 40.00 EUR, paid by Asha → now 'Dinner' 44.00 EUR, paid by Asha"
    )
    assert by_action["payment_recorded"]["summary"] == "recorded payment Ben → Asha 11.00 EUR (awaiting confirmation)"
    assert by_action["payment_recorded"]["user_name"] == "Other"
    assert by_action["payment_rejected"]["summary"].startswith("rejected (money not received) payment Ben → Asha")
    assert by_action["payment_deleted"]["summary"] == "deleted rejected payment Ben → Asha 11.00 EUR"
    assert by_action["member_unclaimed"]["summary"] == "unlinked themselves from Ben"
    # is_me is relative to the caller.
    assert by_action["joined"]["is_me"] is False
    assert {a["action"] for a in _activity(other_client, gid) if a["is_me"]} >= {"joined", "payment_recorded"}
    # Newest first, and the limit applies.
    assert [a["id"] for a in items] == sorted((a["id"] for a in items), reverse=True)
    assert len(_activity(client, gid, limit=3)) == 3
    # Times carry their zone, so browsers do not mistake UTC for local time.
    assert all(a["at"].endswith(("Z", "+00:00")) for a in items)


def test_activity_needs_access(client, other_client, anon, trip):
    gid = trip["id"]
    assert other_client.get(f"/api/groups/{gid}/activity").status_code == 404
    assert anon.get(f"/api/groups/{gid}/activity").status_code == 401
    assert client.get(f"/api/groups/{gid}/activity", params={"limit": 0}).status_code == 422


def test_failed_changes_are_not_recorded(client, trip):
    gid, ids = trip["id"], trip["ids"]
    r = client.post(f"/api/groups/{gid}/members", json={"name": "asha"})  # duplicate name
    assert r.status_code == 409
    bad = expense(ids["Asha"], "10.00", [{"member_id": 999}])
    assert client.post(f"/api/groups/{gid}/expenses", json=bad).status_code == 422
    assert [a["action"] for a in _activity(client, gid)] == ["trip_created"]


def test_demo_and_owner_confirmation_are_recorded(client, other_client, trip):
    demo = client.post("/api/demo").json()
    items = _activity(client, demo["id"])
    assert [a["action"] for a in items] == ["demo_loaded"]
    assert "12 expenses" in items[0]["summary"]
    # Owner confirms a payment to a friend without an account.
    gid, ids = trip["id"], trip["ids"]
    other_client.post("/api/groups/join", json={"code": trip["group"]["invite_code"]})
    s = other_client.post(
        f"/api/groups/{gid}/settlements",
        json={"from_member_id": ids["Ben"], "to_member_id": ids["Chen"], "amount": "5.00"},
    ).json()
    client.post(f"/api/groups/{gid}/settlements/{s['id']}/confirm")
    assert _activity(client, gid)[0]["summary"] == "confirmed payment Ben → Chen 5.00 EUR"


def test_long_summaries_are_cut(client):
    long_name = "N" * 50
    members = [f"{long_name[:-2]}{i:02d}" for i in range(8)]
    g = client.post("/api/groups", json={"name": "Big", "members": members}).json()
    summary = _activity(client, g["id"])[0]["summary"]
    assert len(summary) == MAX_SUMMARY and summary.endswith("…")


def test_deleting_a_trip_deletes_its_activity(client, trip, engine):
    from sqlalchemy import text

    gid = trip["id"]
    assert client.delete(f"/api/groups/{gid}").status_code == 204
    with engine.connect() as conn:
        assert conn.execute(text("SELECT COUNT(*) FROM activity WHERE group_id = :g"), {"g": gid}).scalar() == 0
