"""End-to-end flows in a real browser (Level 2 upgrade 7). Fixtures: tests/e2e/conftest.py."""

import os
import uuid
from pathlib import Path

from playwright.sync_api import expect

SHOTS = Path(__file__).resolve().parents[2] / "docs" / "screenshots"


def screenshot(page, name: str) -> None:
    """Save docs/screenshots/<name>.png when SPLITSMART_E2E_SCREENSHOTS=1 (used for the docs)."""
    if os.environ.get("SPLITSMART_E2E_SCREENSHOTS") == "1":
        page.screenshot(path=str(SHOTS / f"{name}.png"), full_page=True)


def email(name: str) -> str:
    return f"{name.lower()}-{uuid.uuid4().hex[:8]}@e2e.example.com"


def add_expense(page, description: str, amount: str, payer: str) -> None:
    form = page.locator("#expense-form")
    form.locator("input[name=description]").fill(description)
    form.locator("input[name=amount]").fill(amount)
    form.locator("select[name=payer_id]").select_option(label=payer)
    form.locator("#expense-submit").click()
    expect(page.locator("#expense-rows")).to_contain_text(description)


def test_logged_out_visitor_sees_only_the_login(person):
    p = person()
    p.page.goto(p.base + "/")
    expect(p.page.locator("#auth-view")).to_be_visible()
    expect(p.page.locator("#app-view")).to_be_hidden()
    screenshot(p.page, "level2-login")
    form = p.page.locator("#login-form")
    form.locator("input[name=email]").fill("nobody@e2e.example.com")
    form.locator("input[name=password]").fill("wrong-password")
    form.locator("button[type=submit]").click()
    expect(p.page.locator("#error")).to_be_visible()
    expect(p.page.locator("#error-text")).to_have_text("Invalid email or password.")
    p.assert_clean(allowed={(401, "/api/auth/login")})


def test_demo_my_view_add_expense_and_history(person):
    p = person()
    page = p.page
    p.register("Diya", email("diya"))
    expect(page.locator("#welcome")).to_be_visible()
    page.click("#load-demo")
    expect(page.locator("#group-name")).to_have_text("Goa 2026")
    expect(page.locator("#group-role")).to_have_text("you own this trip")
    expect(page.locator("#me-body")).to_contain_text("You are Diya: you get back 23,922.67 INR")
    expect(page.locator("#plan-list li")).to_have_count(4)
    expect(page.locator("#stat-total")).to_contain_text("116,095.00")

    add_expense(page, "Ice cream", "500", "Diya")
    expect(page.locator("#stat-total")).to_contain_text("116,595.00")
    expect(page.locator("#me-body")).to_contain_text("you get back 24,322.67 INR")  # +500 - 100 own share

    page.click("#activity-card summary")
    expect(page.locator("#activity-list li").first).to_contain_text("You added 'Ice cream' 500.00 INR, paid by Diya")
    expect(page.locator("#activity-list")).to_contain_text("loaded the demo trip")
    screenshot(page, "level2-demo-my-view")
    p.assert_clean()  # also catches Content-Security-Policy violations


def test_invite_join_pay_and_confirm(person):
    asha, ben = person(), person()

    # Asha creates a trip, is linked as "Asha" (her account name), and pays for the bus.
    asha.register("Asha", email("asha"))
    form = asha.page.locator("#group-form")
    form.locator("input[name=name]").fill("Hampi")
    form.locator("input[name=members]").fill("Ben, Chen")
    form.locator("button[type=submit]").click()
    expect(asha.page.locator("#group-name")).to_have_text("Hampi")
    expect(asha.page.locator("#me-body")).to_contain_text("You are Asha")
    add_expense(asha.page, "Bus", "300", "Asha")
    code = asha.page.locator("#invite-code").inner_text().strip()

    # Ben opens the invite link, signs up, lands in the trip and says "This is me".
    ben.page.goto(f"{ben.base}/#join={code}")
    expect(ben.page.locator("#join-hint")).to_be_visible()
    ben.register("Ben", email("ben"), path=f"/#join={code}")
    expect(ben.page.locator("#group-name")).to_have_text("Hampi")
    expect(ben.page.locator("#group-role")).to_contain_text("member")
    expect(ben.page.locator("#delete-group")).to_be_hidden()
    ben.page.click("#member-list button[title='I am Ben']")
    expect(ben.page.locator("#me-body")).to_contain_text("You are Ben: you owe 100.00 INR")

    # Ben marks his payment as paid: it waits for Asha.
    ben_line = ben.page.locator("#plan-list li", has_text="Ben pays Asha 100.00")
    ben_line.get_by_role("button", name="Mark paid").click()
    expect(ben.page.locator("#plan-list li", has_text="Ben pays Asha")).to_contain_text("awaiting confirmation")
    expect(ben.page.locator("#settlement-list")).to_contain_text("awaiting confirmation")
    expect(ben.page.locator("#me-body")).to_contain_text("waiting for the receiver to confirm")
    expect(ben.page.locator("#settlement-list button", has_text="Confirm")).to_have_count(0)

    # Asha sees the question and confirms; the balances move.
    asha.page.reload()
    box = asha.page.locator("#me-body .confirm-box")
    expect(box).to_contain_text("Ben says they paid Asha 100.00 INR")
    screenshot(asha.page, "level2-confirm-payment")
    box.get_by_role("button", name="Confirm").click()
    expect(asha.page.locator("#settlement-list")).to_contain_text("confirmed")
    expect(asha.page.locator("#me-body .confirm-box")).to_have_count(0)
    expect(asha.page.locator("#plan-list li")).to_have_count(1)
    expect(asha.page.locator("#plan-list")).to_contain_text("Chen pays Asha 100.00")

    ben.page.reload()
    expect(ben.page.locator("#me-body")).to_contain_text("You are Ben: you are settled up")
    ben.page.click("#activity-card summary")
    expect(ben.page.locator("#activity-list li").first).to_contain_text("Asha confirmed payment Ben → Asha 100.00 INR")
    asha.assert_clean()
    ben.assert_clean()


def test_receiver_rejects_a_payment_not_received(person):
    asha, ben = person(), person()
    asha.register("Asha", email("asha"))
    form = asha.page.locator("#group-form")
    form.locator("input[name=name]").fill("Coorg")
    form.locator("input[name=members]").fill("Ben")
    form.locator("button[type=submit]").click()
    add_expense(asha.page, "Homestay", "1000", "Asha")
    code = asha.page.locator("#invite-code").inner_text().strip()

    ben.register("Ben", email("ben"), path=f"/#join={code}")
    ben.page.click("#member-list button[title='I am Ben']")
    ben.page.locator("#plan-list li", has_text="Ben pays Asha 500.00").get_by_role("button", name="Mark paid").click()
    expect(ben.page.locator("#settlement-list")).to_contain_text("awaiting confirmation")

    asha.page.reload()
    asha.page.once("dialog", lambda d: d.accept())  # "Reject: you did not receive ...?"
    asha.page.locator("#me-body .confirm-box").get_by_role("button", name="Reject").click()
    expect(asha.page.locator("#settlement-list")).to_contain_text("rejected: not received")
    expect(asha.page.locator("#me-body")).to_contain_text("you get back 500.00 INR")  # still owed

    ben.page.reload()
    expect(ben.page.locator("#me-body")).to_contain_text("you owe 500.00 INR")
    expect(ben.page.locator("#settlement-list li", has_text="rejected")).to_contain_text("Delete")
    asha.assert_clean()
    ben.assert_clean()
