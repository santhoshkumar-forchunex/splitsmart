"""Browser end-to-end tests: a real uvicorn server on port 8100 and a real browser via Playwright.

The browser is the installed Microsoft Edge by default (`channel="msedge"`, nothing to download).
Set SPLITSMART_E2E_BROWSER=chromium to use Playwright's own Chromium (CI does this). The tests are
skipped, not failed, when Playwright or the browser is missing or the port is taken.
"""

import os
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pytest

sync_api = pytest.importorskip("playwright.sync_api", reason="Playwright is not installed")

ROOT = Path(__file__).resolve().parents[2]
PORT = int(os.environ.get("SPLITSMART_E2E_PORT", "8100"))
BASE = f"http://127.0.0.1:{PORT}"


def _port_in_use(port: int) -> bool:
    with socket.socket() as s:
        return s.connect_ex(("127.0.0.1", port)) == 0


@pytest.fixture(scope="session")
def base_url(tmp_path_factory):
    if _port_in_use(PORT):
        pytest.skip(f"port {PORT} is in use; set SPLITSMART_E2E_PORT to another port")
    work = tmp_path_factory.mktemp("e2e")
    env = os.environ | {
        "SPLITSMART_DB": str(work / "e2e.db"),
        "SPLITSMART_AUTH_RATE": "1000/60",  # many registrations from one address in a short run
    }
    env.pop("SPLITSMART_SKIP_MIGRATIONS", None)  # a real server migrates its database
    log = (work / "server.log").open("wb")
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:app", "--port", str(PORT)],
        cwd=ROOT,
        env=env,
        stdout=log,
        stderr=subprocess.STDOUT,
    )
    try:
        for _ in range(100):
            try:
                with urllib.request.urlopen(f"{BASE}/api/health", timeout=2) as r:
                    if r.status == 200:
                        break
            except OSError:
                time.sleep(0.1)
        else:
            pytest.fail("E2E server did not start: " + (work / "server.log").read_text(errors="replace"))
        yield BASE
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
        log.close()


@pytest.fixture(scope="session")
def browser(base_url):
    channel = os.environ.get("SPLITSMART_E2E_BROWSER", "msedge")
    with sync_api.sync_playwright() as p:
        try:
            launched = p.chromium.launch(channel=None if channel == "chromium" else channel)
        except sync_api.Error as exc:
            pytest.skip(f"browser '{channel}' is not available: {str(exc).splitlines()[0]}")
        yield launched
        launched.close()


class Person:
    """One user in their own browser context (own cookies), with the page's console errors."""

    def __init__(self, browser, base_url):
        self.base = base_url
        self.context = browser.new_context(viewport={"width": 1280, "height": 900})
        self.context.set_default_timeout(10_000)
        self.page = self.context.new_page()
        self.console_errors: list[str] = []  # script errors and CSP violations
        self.failed: list[tuple[int, str]] = []  # HTTP responses >= 400: (status, path)
        self.page.on("console", self._on_console)
        self.page.on("pageerror", lambda e: self.console_errors.append(str(e)))
        self.page.on("response", self._on_response)

    def _on_console(self, message) -> None:
        # Failed requests are also printed as console errors; they are checked by URL instead.
        if message.type == "error" and not message.text.startswith("Failed to load resource"):
            self.console_errors.append(message.text)

    def _on_response(self, response) -> None:
        if response.status >= 400:
            self.failed.append((response.status, response.url.removeprefix(self.base)))

    def assert_clean(self, allowed: set[tuple[int, str]] = frozenset()) -> None:
        """No script errors or CSP violations; no failed requests except `allowed` and the
        logged-out page's own "am I logged in?" check."""
        assert self.console_errors == [], self.console_errors
        expected = {(401, "/api/auth/me")} | set(allowed)
        assert set(self.failed) <= expected, self.failed

    def register(self, name: str, email: str, path: str = "/") -> None:
        page = self.page
        page.goto(self.base + path)
        page.click("#tab-register")
        form = page.locator("#register-form")
        form.locator("input[name=name]").fill(name)
        form.locator("input[name=email]").fill(email)
        form.locator("input[name=password]").fill("e2e-password-1")
        form.locator("button[type=submit]").click()
        sync_api.expect(page.locator("#app-view")).to_be_visible()
        sync_api.expect(page.locator("#user-name")).to_contain_text(email)


@pytest.fixture()
def person(browser, base_url):
    """Factory: person() -> a new user with a fresh browser context."""
    made: list[Person] = []

    def _make() -> Person:
        p = Person(browser, base_url)
        made.append(p)
        return p

    yield _make
    for p in made:
        p.context.close()
