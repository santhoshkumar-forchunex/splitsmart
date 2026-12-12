"""Record the narrated demo video: docs/video/splitsmart-demo.mp4 (+ .srt subtitles).

SPLITSMART_VIDEO_SMALL=1 records docs/video/splitsmart-demo-small.mp4 instead: 720p, under 7 MB.

How it works, with nothing extra to install (Windows + Microsoft Edge + Playwright, as for the
browser tests):

1. Each narration line is spoken to a WAV file by the built-in Windows voice (System.Speech).
2. A throw-away SplitSmart server starts on port 8100 with its own temporary database.
3. Edge opens a "studio" page that shows the real app in a full-window frame, with a subtitle bar,
   title cards and a visible mouse pointer on top. The studio records its own tab
   (getDisplayMedia + MediaRecorder) together with the voice clips, straight to MP4.
4. Playwright drives the app like a person would while each line is spoken, and the subtitle
   timings are written to an .srt file next to the video.

Run:  .venv\\Scripts\\python.exe scripts/make_demo_video.py
An Edge window opens and plays the demo for about three minutes; leave it alone until it closes.
Your own database (splitsmart.db) and any server on port 8000 are not touched.
"""

from __future__ import annotations

import base64
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
import wave
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "docs" / "video"
PORT = 8100
BASE = f"http://127.0.0.1:{PORT}"
STUDIO = f"{BASE}/__studio"
# SPLITSMART_VIDEO_SMALL=1: a 720p copy under 7 MB (for sharing tools with upload limits).
SMALL = os.environ.get("SPLITSMART_VIDEO_SMALL") == "1"
WIDTH, HEIGHT, FPS, VIDEO_BPS, AUDIO_BPS = (
    (1280, 720, 15, 120_000, 48_000) if SMALL else (1920, 1080, 30, 8_000_000, 128_000)
)
# SPLITSMART_VIDEO_LANG=hi|ta|gu|es|de: narration from scripts/make_voices.py (Meta MMS-TTS clips in
# SPLITSMART_VOICE_DIR/<lang>/); the subtitles stay in English.
LANG = os.environ.get("SPLITSMART_VIDEO_LANG", "en")
VOICE_DIR = Path(os.environ.get("SPLITSMART_VOICE_DIR", ROOT / ".voices"))
NAME = ("splitsmart-demo-small" if SMALL else "splitsmart-demo") + ("" if LANG == "en" else f"-{LANG}")
VOICE = os.environ.get("SPLITSMART_VOICE", "Microsoft Zira Desktop")
PASSWORD = "goademo2026"

# Every spoken line: key -> caption text. SPOKEN overrides how a caption is pronounced.
LINES = {
    "intro1": "This is SplitSmart, a web app for sharing trip expenses with friends.",
    "intro2": "Everyone adds what they paid. The app works out who owes whom, with the fewest possible payments.",
    "signup": "Every person has their own account. Let's sign up as Diya.",
    "demo": "Diya has no trips yet, so we load the demo: a five-day trip to Goa with five friends.",
    "you": "This is the trip. Diya owns it. The You card tells her at a glance "
    "that she gets back about twenty-four thousand rupees.",
    "members": "These are the trip members. Each one can be linked to a friend's own account.",
    "balances": "Balances show who is ahead and who is behind. Together they always add up to zero.",
    "plan": "Settle up turns the balances into a short plan. Just four payments clear every debt.",
    "expense1": "Adding an expense is quick. Diya paid five hundred rupees for ice cream.",
    "expense2": "An expense can be split equally, by exact amounts, or by percentages. This one is split equally.",
    "expense3": "As soon as it is saved, the expense list, the balances and the plan all update.",
    "summary": "The summary shows the total cost, the cost per person, and spending by category.",
    "invite": "Now the group part. Diya shares the trip's invite link with her friends.",
    "join": "Meera opens the link on her own phone, signs up, and joins the trip.",
    "thisisme": "She taps This is me on her name, so the app knows which balance is hers.",
    "markpaid": "Meera has already sent Diya the money by UPI, so she taps Mark paid.",
    "pending": "The payment now waits. It only counts once the person who received it confirms it.",
    "switch": "Now we switch back to Diya's account.",
    "confirm": "Diya is asked: did Meera pay you? The money arrived, so she confirms.",
    "reject": "If the money had never arrived, she could reject it, and the debt would stay open.",
    "history": "Every change is kept in the history: who added, paid or confirmed what, and when.",
    "tech1": "Under the hood, a Python FastAPI server stores everything in a SQLite database. "
    "Money is kept in whole paise, so nothing is lost to rounding.",
    "tech2": "Settle up searches for the fewest payments, and more than three hundred "
    "automated tests check every part of the app.",
    "outro": "SplitSmart was planned, built, tested and documented by Claude Code, working on its own. "
    "Thanks for watching.",
}
SPOKEN = {"markpaid": "Meera has already sent Diya the money by U P I, so she taps Mark paid."}

TTS_PS1 = r"""
param([string]$Jobs, [string]$Voice)
Add-Type -AssemblyName System.Speech
$s = New-Object System.Speech.Synthesis.SpeechSynthesizer
try { $s.SelectVoice($Voice) } catch { }
$s.Rate = 0
$fmt = New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo(24000, [System.Speech.AudioFormat.AudioBitsPerSample]::Sixteen, [System.Speech.AudioFormat.AudioChannel]::Mono)
foreach ($job in (Get-Content -Raw -Encoding UTF8 $Jobs | ConvertFrom-Json)) {
  $s.SetOutputToWaveFile($job.wav, $fmt); $s.Speak($job.text); $s.SetOutputToNull()
}
"""

STUDIO_HTML = """<!doctype html><html><head><meta charset="utf-8"><style>
html,body{margin:0;height:100%;overflow:hidden;background:#f5f6f8;font-family:"Segoe UI",system-ui,sans-serif}
#app{position:absolute;inset:0;width:100%;height:100%;border:0}
#cap{position:absolute;left:50%;bottom:26px;transform:translateX(-50%);width:max-content;max-width:1100px;
  padding:10px 22px;border-radius:10px;background:rgba(17,24,39,.88);color:#fff;font-size:25px;line-height:1.35;
  text-align:center;opacity:0;transition:opacity .25s;pointer-events:none}
#card{position:absolute;inset:0;display:flex;flex-direction:column;justify-content:center;align-items:center;
  background:linear-gradient(135deg,#1e4fae,#2f6fde 55%,#137a3f);color:#fff;text-align:center;opacity:0;
  transition:opacity .6s;pointer-events:none;padding:0 120px}
#card h1{font-size:72px;margin:0 0 10px;letter-spacing:-1px} #card h2{font-size:40px;margin:0 0 22px}
#card p{font-size:28px;margin:6px 0;opacity:.95;max-width:980px}
#card ul{font-size:27px;text-align:left;line-height:1.7;margin:8px 0 0}
#card .small{font-size:20px;opacity:.8;margin-top:28px}
#cursor{position:absolute;left:640px;top:420px;width:26px;height:26px;pointer-events:none;
  transition:left .6s ease,top .6s ease;filter:drop-shadow(0 2px 3px rgba(0,0,0,.4));z-index:5}
#ring{position:absolute;width:44px;height:44px;margin:-22px 0 0 -22px;border-radius:50%;border:3px solid #f59e0b;
  opacity:0;pointer-events:none;z-index:4}
#ring.on{animation:ping .5s ease-out}
@keyframes ping{from{opacity:1;transform:scale(.4)}to{opacity:0;transform:scale(1.3)}}
#go{position:absolute;left:8px;top:8px;z-index:9}
</style></head><body>
<iframe id="app" name="app" src="/"></iframe>
<div id="card"></div><div id="cap"></div><div id="ring"></div>
<svg id="cursor" viewBox="0 0 24 24"><path d="M3 2l7 19 2.6-7.4L20 11z" fill="#111" stroke="#fff" stroke-width="1.5"/></svg>
<button id="go">start</button>
<script>
let ac, dest, rec, parts = [], t0 = 0, mime = "";
const $ = (id) => document.getElementById(id);
window.studio = {
  now() { return (performance.now() - t0) / 1000; },
  async say(b64, text) {
    const bytes = Uint8Array.from(atob(b64), (c) => c.charCodeAt(0));
    const buf = await ac.decodeAudioData(bytes.buffer);
    const src = ac.createBufferSource(); src.buffer = buf; src.connect(dest);
    $("cap").textContent = text; $("cap").style.opacity = 1;
    const start = this.now(); src.start();
    return { start, dur: buf.duration };
  },
  caption(on) { $("cap").style.opacity = on ? 1 : 0; },
  card(html) { if (html) $("card").innerHTML = html; $("card").style.opacity = html ? 1 : 0; },
  pointer(x, y) { $("cursor").style.left = (x - 4) + "px"; $("cursor").style.top = (y - 2) + "px"; },
  ping(x, y) { const r = $("ring"); r.style.left = x + "px"; r.style.top = y + "px";
    r.classList.remove("on"); void r.offsetWidth; r.classList.add("on"); },
  stop() { return new Promise((resolve) => {
    rec.onstop = () => { const blob = new Blob(parts, { type: mime }); const a = document.createElement("a");
      a.href = URL.createObjectURL(blob); a.download = "splitsmart-demo.mp4"; document.body.append(a); a.click(); resolve(); };
    rec.stop(); }); },
};
$("go").onclick = async () => {
  $("go").remove();
  const screen = await navigator.mediaDevices.getDisplayMedia({ video: { frameRate: 30 }, audio: false, preferCurrentTab: true });
  // Draw the capture onto a fixed-size canvas (W x H) and record that: the encoder needs a frame
  // size that never changes, and the tab capture's size can change while the window settles.
  const v = document.createElement("video");
  v.muted = true; v.srcObject = screen;
  v.style.cssText = "position:fixed;left:0;top:0;width:2px;height:2px;opacity:0.01;pointer-events:none";
  document.body.append(v); await v.play();
  const cv = document.createElement("canvas"); const W = __W__, H = __H__; cv.width = W; cv.height = H;
  const g = cv.getContext("2d");
  (function draw() {
    const w = v.videoWidth, h = v.videoHeight;
    if (w && h) {
      const k = Math.min(W / w, H / h);
      g.fillStyle = "#f5f6f8"; g.fillRect(0, 0, W, H);
      g.drawImage(v, (W - w * k) / 2, (H - h * k) / 2, w * k, h * k);
    }
    requestAnimationFrame(draw);
  })();
  ac = new AudioContext({ sampleRate: 48000 }); dest = ac.createMediaStreamDestination();
  const stream = new MediaStream([...cv.captureStream(__FPS__).getVideoTracks(), ...dest.stream.getAudioTracks()]);
  mime = ["video/mp4;codecs=avc1.640028,mp4a.40.2", "video/mp4", "video/webm;codecs=vp9,opus"]
    .find((t) => MediaRecorder.isTypeSupported(t));
  rec = new MediaRecorder(stream, { mimeType: mime, videoBitsPerSecond: __VBR__, audioBitsPerSecond: __ABR__ });
  rec.ondataavailable = (e) => parts.push(e.data);
  await new Promise((r) => setTimeout(r, 600));  // let the window settle before frame one
  rec.start(1000); t0 = performance.now(); window.__mime = mime;
};
</script></body></html>"""

TITLE_CARD = """<h1>SplitSmart</h1><p>Share trip expenses with friends.</p>
<p>See who owes whom, and settle up with the fewest payments.</p>"""
TECH_CARD = """<h2>How it works</h2><ul>
<li>Python FastAPI server, SQLite database, one-page web app</li>
<li>Money stored in whole paise: no rounding errors</li>
<li>Splits: equal, exact amounts, percentages</li>
<li>Settle up: fewest payments (exact search for groups up to 8)</li>
<li>Accounts, invite links, pay &rarr; confirm, full history</li>
<li>336 automated tests, 99% code coverage, browser tests</li></ul>"""
END_CARD = """<h1>SplitSmart</h1><p>Planned, built, tested and documented by Claude Code, working on its own.</p>
<p class="small">Project documentation: docs/PROJECT-OVERVIEW.md</p>"""


def speak_all(work: Path) -> dict[str, tuple[str, float]]:
    """Synthesize every line; returns key -> (base64 WAV, seconds)."""
    if LANG != "en":
        work = VOICE_DIR / LANG
        missing = [k for k in LINES if not (work / f"{k}.wav").exists()]
        if missing:
            sys.exit(f"Missing {LANG} clips in {work}: {missing}. Run scripts/make_voices.py first.")
        return {k: _clip(work / f"{k}.wav") for k in LINES}
    jobs = [{"wav": str(work / f"{k}.wav"), "text": SPOKEN.get(k, t)} for k, t in LINES.items()]
    (work / "jobs.json").write_text(json.dumps(jobs), encoding="utf-8")
    (work / "tts.ps1").write_text(TTS_PS1, encoding="utf-8")
    subprocess.run(
        [
            "powershell",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(work / "tts.ps1"),
            "-Jobs",
            str(work / "jobs.json"),
            "-Voice",
            VOICE,
        ],
        check=True,
    )
    return {k: _clip(work / f"{k}.wav") for k in LINES}


def _clip(path: Path) -> tuple[str, float]:
    with wave.open(str(path)) as w:
        seconds = w.getnframes() / w.getframerate()
    return base64.b64encode(path.read_bytes()).decode(), seconds


def start_server(work: Path) -> subprocess.Popen:
    with socket.socket() as s:
        if s.connect_ex(("127.0.0.1", PORT)) == 0:
            sys.exit(f"Port {PORT} is in use; stop whatever runs there first.")
    env = os.environ | {"SPLITSMART_DB": str(work / "video.db"), "SPLITSMART_AUTH_RATE": "1000/60"}
    env.pop("SPLITSMART_SKIP_MIGRATIONS", None)
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:app", "--port", str(PORT)],
        cwd=ROOT,
        env=env,
        stdout=(work / "server.log").open("wb"),
        stderr=subprocess.STDOUT,
    )
    for _ in range(100):
        try:
            with urllib.request.urlopen(f"{BASE}/api/health", timeout=2):
                return proc
        except OSError:
            time.sleep(0.1)
    proc.kill()
    sys.exit("Server did not start: " + (work / "server.log").read_text(errors="replace"))


def srt_time(t: float) -> str:
    ms = int(round(t * 1000))
    return f"{ms // 3600000:02}:{ms // 60000 % 60:02}:{ms // 1000 % 60:02},{ms % 1000:03}"


class Director:
    """Drives the app inside the studio frame and keeps the narration in step."""

    def __init__(self, page, clips):
        self.page, self.clips, self.subs = page, clips, []
        self.app = page.frame_locator("#app")

    @property
    def frame(self):
        return self.page.frame(name="app")

    def say(self, key: str, action=None, pause: float = 0.35) -> None:
        b64, seconds = self.clips[key]
        info = self.page.evaluate("([b, t]) => studio.say(b, t)", [b64, LINES[key]])
        ends = time.monotonic() + seconds
        if action:
            action()
        time.sleep(max(0.0, ends - time.monotonic()) + pause)
        self.subs.append((info["start"], info["start"] + seconds, LINES[key]))

    def card(self, html: str | None) -> None:
        self.page.evaluate("(h) => studio.card(h)", html or "")
        time.sleep(0.7)

    def scroll_to(self, selector: str, block: str = "center") -> None:
        self.frame.evaluate(
            "([s, b]) => document.querySelector(s).scrollIntoView({behavior: 'smooth', block: b})", [selector, block]
        )
        time.sleep(1.0)

    def point(self, locator) -> None:
        locator.scroll_into_view_if_needed()
        box = locator.bounding_box()
        x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
        self.page.evaluate("([x, y]) => studio.pointer(x, y)", [x, y])
        time.sleep(0.7)
        return x, y

    def click(self, selector: str, **kw) -> None:
        loc = self.app.locator(selector, **kw).first
        x, y = self.point(loc)
        self.page.evaluate("([x, y]) => studio.ping(x, y)", [x, y])
        loc.click()
        time.sleep(0.4)

    def type(self, selector: str, text: str) -> None:
        loc = self.app.locator(selector).first
        self.point(loc)
        loc.click()
        loc.press_sequentially(text, delay=45)

    def highlight(self, selector: str, seconds: float = 0) -> None:
        self.frame.evaluate(
            """(s) => { const el = document.querySelector(s); el.style.transition = 'box-shadow .3s';
            el.style.boxShadow = '0 0 0 4px #f59e0b'; setTimeout(() => el.style.boxShadow = '', 3500); }""",
            selector,
        )
        time.sleep(seconds)

    def wait_text(self, selector: str, text: str) -> None:
        self.app.locator(selector).filter(has_text=text).first.wait_for()


def run_demo(d: Director) -> None:
    app = d.app
    d.card(TITLE_CARD)
    d.say("intro1", pause=0.2)
    d.say("intro2")
    d.card(None)

    def signup():
        d.click("#tab-register")
        d.type("#register-form input[name=name]", "Diya")
        d.type("#register-form input[name=email]", "diya@example.com")
        d.type("#register-form input[name=password]", PASSWORD)
        d.click("#register-form button[type=submit]")
        app.locator("#welcome").wait_for()

    d.say("signup", signup)
    d.say("demo", lambda: (d.click("#load-demo"), d.wait_text("#group-name", "Goa 2026")))
    d.say("you", lambda: (d.scroll_to("#me-card"), d.highlight("#me-card")))
    d.say("members", lambda: (d.scroll_to("#member-list"), d.highlight("#member-list")))
    d.say("balances", lambda: (d.scroll_to("#balance-list"), d.highlight("#balance-list")))
    d.say("plan", lambda: d.highlight("#plan-list"))

    def expense_start():
        d.scroll_to("#expense-form")
        d.type("#expense-form input[name=description]", "Ice cream")
        d.type("#expense-form input[name=amount]", "500")
        d.point(app.locator("#expense-form select[name=payer_id]"))
        app.locator("#expense-form select[name=payer_id]").select_option(label="Diya")

    def expense_split():
        d.click("#expense-form input[value=percent]")
        time.sleep(1.2)
        d.click("#expense-form input[value=exact]")
        time.sleep(1.0)
        d.click("#expense-form input[value=equal]")

    def expense_save():
        d.click("#expense-submit")
        d.wait_text("#expense-rows", "Ice cream")
        d.scroll_to("#expense-rows", block="start")
        d.highlight("#expense-rows tr:first-child")

    d.say("expense1", expense_start)
    d.say("expense2", expense_split)
    d.say("expense3", expense_save)
    d.say("summary", lambda: (d.scroll_to("#category-chart"), d.highlight("#stat-total")))

    code = app.locator("#invite-code").inner_text().strip()
    d.say(
        "invite",
        lambda: (d.scroll_to("#invite-code"), d.highlight("#invite-code"), d.point(app.locator("#copy-invite"))),
    )

    def join():
        d.click("#logout")
        app.locator("#auth-view").wait_for()
        d.frame.goto(f"{BASE}/?invite#join={code}")
        app.locator("#join-hint").wait_for()
        d.click("#tab-register")
        d.type("#register-form input[name=name]", "Meera")
        d.type("#register-form input[name=email]", "meera@example.com")
        d.type("#register-form input[name=password]", PASSWORD)
        d.click("#register-form button[type=submit]")
        d.wait_text("#group-name", "Goa 2026")

    d.say("join", join)
    d.say(
        "thisisme",
        lambda: (
            d.scroll_to("#member-list"),
            d.click("#member-list button[title='I am Meera']"),
            d.wait_text("#me-body", "You are Meera"),
        ),
    )

    def mark_paid():
        d.scroll_to("#plan-list")
        d.click("#plan-list li:has-text('Meera pays Diya') button:has-text('Mark paid')")
        d.wait_text("#settlement-list", "awaiting confirmation")

    d.say("markpaid", mark_paid)
    d.say("pending", lambda: d.highlight("#settlement-list"))

    def switch():
        d.scroll_to("#user-box", block="start")
        d.click("#logout")
        app.locator("#auth-view").wait_for()
        d.type("#login-form input[name=email]", "diya@example.com")
        d.type("#login-form input[name=password]", PASSWORD)
        d.click("#login-form button[type=submit]")
        app.locator("#me-body .confirm-box").wait_for()

    def confirm():
        d.scroll_to("#me-card")
        d.highlight("#me-card", 0.8)
        d.click("#me-body .confirm-box button:has-text('Confirm')")
        d.wait_text("#settlement-list", "confirmed")

    d.say("switch", switch)
    d.say("confirm", confirm)
    d.say("reject", lambda: (d.scroll_to("#settlement-list"), d.highlight("#settlement-list")))
    d.say(
        "history",
        lambda: (d.scroll_to("#activity-card"), d.click("#activity-card summary"), d.highlight("#activity-list")),
    )
    d.page.evaluate("studio.caption(false)")
    d.card(TECH_CARD)
    d.say("tech1", pause=0.2)
    d.say("tech2")
    d.card(END_CARD)
    d.say("outro", pause=1.2)


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        print("Speaking the narration ...")
        clips = speak_all(work)
        print(f"  {len(clips)} lines, {sum(s for _, s in clips.values()):.0f} s of speech")
        server = start_server(work)
        try:
            with sync_playwright() as p:
                browser = p.chromium.launch(
                    channel="msedge",
                    headless=False,
                    args=[
                        "--auto-accept-this-tab-capture",
                        "--autoplay-policy=no-user-gesture-required",
                        "--window-size=1040,700",
                        "--window-position=0,0",
                        "--disable-backgrounding-occluded-windows",
                        "--disable-renderer-backgrounding",
                        "--disable-background-timer-throttling",
                    ],
                )
                # No fixed viewport: with Windows display scaling a fixed one confuses the tab capture.
                # A 1040-wide window keeps the page close to 16:9 even at 150 % scaling on a 1080p screen.
                context = browser.new_context(no_viewport=True, accept_downloads=True, color_scheme="light")
                context.set_default_timeout(15_000)

                def unframe(route):
                    """Only in this recording browser: let the app show inside the studio frame."""
                    if route.request.url == STUDIO:
                        html = (
                            STUDIO_HTML.replace("__W__", str(WIDTH))
                            .replace("__H__", str(HEIGHT))
                            .replace("__FPS__", str(FPS))
                            .replace("__VBR__", str(VIDEO_BPS))
                            .replace("__ABR__", str(AUDIO_BPS))
                        )
                        return route.fulfill(body=html, content_type="text/html")
                    response = route.fetch()
                    headers = {
                        k: v
                        for k, v in response.headers.items()
                        if k.lower() not in ("x-frame-options", "content-security-policy")
                    }
                    route.fulfill(response=response, headers=headers)

                context.route(f"{BASE}/**", unframe)
                page = context.new_page()
                page.goto(STUDIO)
                page.frame_locator("#app").locator("#auth-view").wait_for()
                page.click("#go")
                page.wait_for_function("window.__mime")
                mime = page.evaluate("window.__mime")
                print(f"Recording ({mime}) ...")
                director = Director(page, clips)
                run_demo(director)
                with page.expect_download(timeout=60_000) as download:
                    page.evaluate("studio.stop()")
                ext = "mp4" if "mp4" in mime else "webm"
                video = OUT_DIR / f"{NAME}.{ext}"
                download.value.save_as(video)
                browser.close()
        finally:
            server.terminate()
            try:
                server.wait(timeout=10)
            except subprocess.TimeoutExpired:
                server.kill()

    srt = "\n".join(
        f"{i}\n{srt_time(a)} --> {srt_time(b)}\n{text}\n" for i, (a, b, text) in enumerate(director.subs, 1)
    )
    if not SMALL and LANG == "en":  # the small copy has the same narration; keep the full version's timings
        (OUT_DIR / "splitsmart-demo.srt").write_text(srt, encoding="utf-8")
    print(
        f"Saved {video.relative_to(ROOT)} ({video.stat().st_size / 1e6:.1f} MB, "
        f"about {director.subs[-1][1]:.0f} s) and splitsmart-demo.srt"
    )


if __name__ == "__main__":
    main()
