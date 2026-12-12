"""Sharing a trip: who can see it, invite codes, "This is me", owner-only actions, edit rights, races."""

from datetime import UTC, datetime

from sqlalchemy import insert, text, update
from sqlalchemy.orm import object_session

from app.models import GroupAccess, Member
from app.routes import groups as groups_routes
from tests.conftest import expense


def test_other_users_cannot_see_a_trip(client, other_client, trip):
    gid = trip["id"]
    assert other_client.get("/api/groups").json() == []
    for path in ("", "/expenses", "/balances", "/settle-up", "/summary", "/settlements", "/export/balances.csv"):
        r = other_client.get(f"/api/groups/{gid}{path}")
        assert r.status_code == 404 and r.json()["detail"] == f"Group {gid} not found.", path
    body = expense(trip["ids"]["Asha"], "10", [{"member_id": trip["ids"]["Ben"]}])
    assert other_client.post(f"/api/groups/{gid}/expenses", json=body).status_code == 404
    assert other_client.delete(f"/api/groups/{gid}").status_code == 404


def test_join_with_invite_code(client, other_client, trip):
    gid, code = trip["id"], trip["group"]["invite_code"]
    assert trip["group"]["role"] == "owner" and len(code) == 10
    joined = other_client.post("/api/groups/join", json={"code": f" {code[:5].lower()}-{code[5:]} "})
    assert joined.status_code == 200
    assert joined.json()["role"] == "member" and joined.json()["id"] == gid
    assert other_client.post("/api/groups/join", json={"code": code}).status_code == 200  # idempotent
    assert [g["role"] for g in other_client.get("/api/groups").json()] == ["member"]
    body = expense(trip["ids"]["Asha"], "10", [{"member_id": trip["ids"]["Ben"]}])
    assert other_client.post(f"/api/groups/{gid}/expenses", json=body).status_code == 201


def test_join_unknown_code(other_client):
    r = other_client.post("/api/groups/join", json={"code": "ZZZZZZZZZZ"})
    assert r.status_code == 404 and "Invite code not found" in r.json()["detail"]
    assert other_client.post("/api/groups/join", json={"code": "ab"}).status_code == 422


def test_owner_only_actions(client, other_client, trip):
    gid = trip["id"]
    other_client.post("/api/groups/join", json={"code": trip["group"]["invite_code"]})
    for method, path, action in [
        ("DELETE", f"/api/groups/{gid}", "delete the trip"),
        ("DELETE", f"/api/groups/{gid}/members/{trip['ids']['Dev']}", "remove members"),
        ("POST", f"/api/groups/{gid}/invite", "change the invite code"),
    ]:
        r = other_client.request(method, path)
        assert r.status_code == 403 and r.json()["detail"] == f"Only the trip owner can {action}.", path
    assert client.delete(f"/api/groups/{gid}/members/{trip['ids']['Dev']}").status_code == 204


def test_regenerate_invite_invalidates_old_code(client, other_client, trip):
    old = trip["group"]["invite_code"]
    new = client.post(f"/api/groups/{trip['id']}/invite").json()["invite_code"]
    assert new != old
    assert other_client.post("/api/groups/join", json={"code": old}).status_code == 404
    assert other_client.post("/api/groups/join", json={"code": new}).status_code == 200


def test_claim_and_unclaim_members(client, other_client, trip):
    gid, ids = trip["id"], trip["ids"]
    other_client.post("/api/groups/join", json={"code": trip["group"]["invite_code"]})
    r = other_client.post(f"/api/groups/{gid}/members/{ids['Ben']}/claim")
    assert r.status_code == 200 and r.json()["is_me"]
    assert other_client.post(f"/api/groups/{gid}/members/{ids['Ben']}/claim").status_code == 200  # again: no-op
    g = other_client.get(f"/api/groups/{gid}").json()
    assert g["me_member_id"] == ids["Ben"]
    assert [m["name"] for m in g["members"] if m["linked"]] == ["Ben"]
    # Owner sees Ben as linked, but not as "me".
    owner_view = client.get(f"/api/groups/{gid}").json()
    assert owner_view["me_member_id"] is None and any(m["linked"] and not m["is_me"] for m in owner_view["members"])
    # One member per user; one user per member.
    assert other_client.post(f"/api/groups/{gid}/members/{ids['Chen']}/claim").status_code == 409
    assert client.post(f"/api/groups/{gid}/members/{ids['Ben']}/claim").status_code == 409
    # Only the linked user or the owner may unlink.
    client.post(f"/api/groups/{gid}/members/{ids['Asha']}/claim")
    assert other_client.delete(f"/api/groups/{gid}/members/{ids['Asha']}/claim").status_code == 403
    assert other_client.delete(f"/api/groups/{gid}/members/{ids['Ben']}/claim").status_code == 204
    assert other_client.delete(f"/api/groups/{gid}/members/{ids['Ben']}/claim").status_code == 409
    assert client.delete(f"/api/groups/{gid}/members/{ids['Asha']}/claim").status_code == 204
    assert client.post(f"/api/groups/{gid}/members/999/claim").status_code == 404


def test_add_member_as_me(client, trip):
    r = client.post(f"/api/groups/{trip['id']}/members", json={"name": "Tess", "is_me": True})
    assert r.status_code == 201 and r.json()["is_me"]
    assert client.get(f"/api/groups/{trip['id']}").json()["me_member_id"] == r.json()["id"]
    again = client.post(f"/api/groups/{trip['id']}/members", json={"name": "Tess2", "is_me": True})
    assert again.status_code == 409


def test_create_group_with_my_name(client):
    g = client.post("/api/groups", json={"name": "T", "members": ["Ann", "Bob"], "my_name": "Zoe"}).json()
    assert [m["name"] for m in g["members"]] == ["Zoe", "Ann", "Bob"]
    assert g["me_member_id"] == g["members"][0]["id"]
    g2 = client.post("/api/groups", json={"name": "T2", "members": ["Ann", "Bob"], "my_name": "bob"}).json()
    assert [m["name"] for m in g2["members"]] == ["Ann", "Bob"]
    assert g2["me_member_id"] == g2["members"][1]["id"]


def test_expense_edit_permissions(client, other_client, trip):
    gid, ids = trip["id"], trip["ids"]
    other_client.post("/api/groups/join", json={"code": trip["group"]["invite_code"]})
    owners = client.post(
        f"/api/groups/{gid}/expenses", json=expense(ids["Asha"], "10", [{"member_id": ids["Ben"]}])
    ).json()
    mine = other_client.post(
        f"/api/groups/{gid}/expenses", json=expense(ids["Ben"], "20", [{"member_id": ids["Asha"]}])
    ).json()
    flags = {x["id"]: x["can_edit"] for x in other_client.get(f"/api/groups/{gid}/expenses").json()}
    assert flags == {owners["id"]: False, mine["id"]: True}
    edit = expense(ids["Ben"], "25", [{"member_id": ids["Asha"]}])
    assert other_client.put(f"/api/groups/{gid}/expenses/{mine['id']}", json=edit).status_code == 200
    r = other_client.put(f"/api/groups/{gid}/expenses/{owners['id']}", json=edit)
    assert r.status_code == 403 and "Only the person who added this expense" in r.json()["detail"]
    assert other_client.delete(f"/api/groups/{gid}/expenses/{owners['id']}").status_code == 403
    assert client.delete(f"/api/groups/{gid}/expenses/{mine['id']}").status_code == 204  # owner may


def test_first_account_adopts_trips_created_before_accounts(engine, make_client):
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO groups (name, currency, is_demo, created_at, invite_code) "
                "VALUES ('Old trip', 'INR', 0, '2026-01-01', 'OLDTRIP234')"
            )
        )
    first = make_client("first@example.com")
    second = make_client("second@example.com")
    assert [(g["name"], g["role"]) for g in first.get("/api/groups").json()] == [("Old trip", "owner")]
    assert second.get("/api/groups").json() == []


def test_demo_is_per_user(client, other_client):
    mine = client.post("/api/demo").json()
    theirs = other_client.post("/api/demo").json()
    assert mine["role"] == "owner"
    assert next(m for m in mine["members"] if m["id"] == mine["me_member_id"])["name"] == "Diya"
    again = client.post("/api/demo").json()
    assert client.get(f"/api/groups/{mine['id']}").status_code == 404
    assert other_client.get(f"/api/groups/{theirs['id']}").status_code == 200  # untouched
    assert [g["id"] for g in client.get("/api/groups").json()] == [again["id"]]


def test_claim_race_same_member(client, other_client, trip, monkeypatch):
    """someone else links the member between our check and our write."""
    gid, ids = trip["id"], trip["ids"]
    other_client.post("/api/groups/join", json={"code": trip["group"]["invite_code"]})
    other_id = other_client.user["id"]

    def concurrent_claim(access):
        db = object_session(access.group)
        db.execute(update(Member).where(Member.id == ids["Ben"]).values(user_id=other_id))

    monkeypatch.setattr(groups_routes, "_ensure_not_linked_elsewhere", concurrent_claim)
    r = client.post(f"/api/groups/{gid}/members/{ids['Ben']}/claim")
    assert r.status_code == 409 and r.json()["detail"] == "Ben was just linked to another account."
    members = {m["name"]: m for m in client.get(f"/api/groups/{gid}").json()["members"]}
    assert members["Ben"]["linked"] is False  # rolled back, nobody linked by the race


def test_claim_race_two_members_same_user(client, trip, monkeypatch):
    """one user claims two members at once -> 409, not 500."""
    gid, ids = trip["id"], trip["ids"]
    assert client.post(f"/api/groups/{gid}/members/{ids['Asha']}/claim").status_code == 200
    monkeypatch.setattr(groups_routes, "_ensure_not_linked_elsewhere", lambda access: None)
    r = client.post(f"/api/groups/{gid}/members/{ids['Ben']}/claim")
    assert r.status_code == 409 and "already linked to another member" in r.json()["detail"]
    assert client.get(f"/api/groups/{gid}").json()["me_member_id"] == ids["Asha"]


def test_join_race_same_user(client, other_client, trip, monkeypatch):
    """a second join request committed first -> 200, not 500."""
    original = groups_routes.grant

    def grant_after_concurrent_join(group, user, role):
        db = object_session(group)
        db.execute(
            insert(GroupAccess).values(group_id=group.id, user_id=user.id, role=role, joined_at=datetime.now(UTC))
        )
        db.commit()  # the other request wins
        return original(group, user, role)

    monkeypatch.setattr(groups_routes, "grant", grant_after_concurrent_join)
    r = other_client.post("/api/groups/join", json={"code": trip["group"]["invite_code"]})
    assert r.status_code == 200 and r.json()["role"] == "member"
