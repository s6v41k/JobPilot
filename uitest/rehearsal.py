"""Rehearse the demo with the REAL model, in a real (headless) browser, and time every step.

    python -m uitest.rehearsal --part 1     # Profile check + scenario S1 (find and compare)
    python -m uitest.rehearsal --part 2     # S2 (Dutch) and S4 (astronaut)
    python -m uitest.rehearsal --part 3     # Jobs tab (filter, match, letter) and Tracker
    python -m uitest.rehearsal --part 4     # extras: Map, a knowledge question, watchlist

Every part takes a few minutes (a 7B model on a CPU), so the rehearsal is split into parts that each fit in one go.
It is SAFE to run: the real server is started on a temporary COPY of your database with a fictional CV and
without Adzuna keys, so your tracker, profile and Adzuna budget are never touched.
Run it on the demo laptop the day before: it tells you how long each step really takes THERE.
Screenshots go to eval/results/ui/rehearsal_*.png. Exit code 1 if a step failed.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

from app.config import ROOT_DIR, get_settings
from uitest.cdp import Browser
from uitest.smoke import SHOTS, check, click, count, results, set_value, tab_button, text

PORT = 8021
CHAT_TIMEOUT = 420          # seconds a chat answer may take before the step counts as failed (the demo plan says 90 s to plan B)


# ------------------------------------------------------------------------- safe real server
def start_real_server() -> tuple[subprocess.Popen, Path]:
    """The REAL app (real model, real vacancy list) on a temporary copy of the database."""
    source = get_settings().db_file
    if not Path(source).exists():
        raise SystemExit("No database yet: start the app once (python -m app.main) so the vacancy list is downloaded.")
    work = Path(tempfile.mkdtemp())
    target = work / "rehearsal.db"
    shutil.copy(source, target)
    env = {**os.environ, "DB_PATH": str(target), "ADZUNA_APP_ID": "", "ADZUNA_APP_KEY": "", "AUTO_REFRESH": "0",
           "LOG_DIR": str(work / "logs")}
    seed_code = ("from app import db\n"
                 "from eval.run_scenario import sample_profile\n"
                 "profile, cv_text = sample_profile('emma_verbeke')\n"
                 "with db.connect() as conn:\n"
                 "    for table in ('applications', 'seen_jobs', 'searches'):\n"
                 "        conn.execute('DELETE FROM ' + table)\n"
                 "    db.save_profile(conn, profile, cv_text=cv_text)\n")
    seed = subprocess.run([sys.executable, "-c", seed_code], cwd=ROOT_DIR, env=env, capture_output=True, text=True)
    if seed.returncode:
        raise SystemExit("Could not prepare the database copy: " + seed.stderr[-300:])
    proc = subprocess.Popen([sys.executable, "-c",
                             f"import uvicorn; uvicorn.run('app.main:app', host='127.0.0.1', port={PORT}, log_level='warning')"],
                            cwd=ROOT_DIR, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(120):
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{PORT}/api/health", timeout=2)
            return proc, work
        except Exception:
            time.sleep(1)
    proc.terminate()
    raise SystemExit("The server did not start.")


def api(path: str):
    return json.load(urllib.request.urlopen(f"http://127.0.0.1:{PORT}/{path}", timeout=60))


# ---------------------------------------------------------------------------------- helpers
def timed(label: str):
    class Timer:
        def __enter__(self):
            self.t0 = time.perf_counter()
            return self

        def __exit__(self, *exc):
            print(f"      ({label}: {time.perf_counter() - self.t0:.0f} s)")
    return Timer()


def wait_ready(b: Browser) -> None:
    """The status bar shows the model name, without 'loading...' once the warm-up is done."""
    with timed("model warm-up"):
        ok = b.wait_for("(document.querySelector('.pill') || {innerText: ''}).innerText.includes('qwen') "
                        "&& !document.querySelector('.pill').innerText.includes('loading')", timeout=300)
    check(ok, "the status bar shows the model, warmed up (no 'loading...')")


def ask(b: Browser, question: str, label: str) -> float:
    """Type a question like the driver would, wait for the answer, return the seconds it took."""
    b.js("document.querySelector('textarea').focus()")
    b.type(question)
    t0 = time.perf_counter()
    b.enter()
    done = b.wait_for("!!document.querySelector('.send') && !document.querySelector('.thinking')", timeout=CHAT_TIMEOUT)
    secs = time.perf_counter() - t0
    check(done, f"{label}: the answer arrives within {CHAT_TIMEOUT} s (took {secs:.0f} s; the demo plan switches to plan B after 90 s without a first answer)")
    b.pump(1.0)
    return secs


def last_answer(b: Browser) -> str:
    return b.js("(() => { const m = [...document.querySelectorAll('.msg.assistant .bubble:not(.thinking)')].pop(); return m ? m.innerText : ''; })()") or ""


def chips(b: Browser) -> list[str]:
    return b.js("[...document.querySelectorAll('.msg:last-child .chip b')].map(e => e.innerText)") or []


def new_chat(b: Browser) -> None:
    click(b, "button", "New chat")
    b.pump(0.8)


# --------------------------------------------------------------------------------- the parts
def part1(b: Browser) -> None:
    b.goto(f"http://127.0.0.1:{PORT}/", wait=3)
    wait_ready(b)
    tab_button(b, "Profile")
    b.pump(1)
    check("Emma" in (b.js("document.querySelector(\".profile input[maxlength='80']\").value") or ""), "Profile: the fictional CV profile is loaded")
    click(b, ".panel .btn", "Quick check")
    check(b.wait_for("document.querySelectorAll('.checks li').length >= 10", timeout=120), "Profile: the system check lists its checks")
    verdict = text(b, ".verdict")
    check("READY" in verdict and "NOT READY" not in verdict, f"Profile: the system check says READY ({verdict[:60]!r})")
    b.screenshot(SHOTS / "rehearsal_1_check.png")

    tab_button(b, "Chat")
    secs = ask(b, "Find student jobs in Brussels and tell me which one fits my CV best", "S1")
    names = chips(b)
    check("search_jobs" in names and "match_cv" in names, f"S1: the agent chose search_jobs and match_cv by itself (got {names})")
    cards = count(b, ".msg:last-child .job")
    scores = b.js("[...document.querySelectorAll('.msg:last-child .score')].map(e => e.innerText)") or []
    check(cards >= 3 and len(scores) >= 3, f"S1: vacancy cards with match scores appear ({cards} cards, scores {scores})")
    answer = last_answer(b)
    check(len(answer) > 40 and "could not verify" not in answer and "Sorry" not in answer, f"S1: a real answer, not the guard's apology ({answer[:90]!r})")
    check("Le Forem" in text(b, ".msg:last-child .foot"), "S1: the data source is shown under the answer")
    b.js("document.querySelector('.msg:last-child details.trace').open = true")
    check("match_cv" in text(b, ".msg:last-child details.trace"), "S1: the tool trace shows every decision")
    b.screenshot(SHOTS / "rehearsal_1_s1.png")
    print(f"      S1 total {secs:.0f} s (plan: about 2 min live)")
    check(not b.problems, f"no console errors or exceptions {b.problems or ''}")


def part2(b: Browser) -> None:
    from app.agent.language import dominant_language
    b.goto(f"http://127.0.0.1:{PORT}/", wait=3)
    wait_ready(b)
    ask(b, "Zoek een stage in Antwerpen", "S2")
    answer = last_answer(b)
    check(count(b, ".msg:last-child .job") >= 1, "S2: vacancy cards appear")
    check(dominant_language(answer) == "nl", f"S2: the answer is in Dutch ({answer[:80]!r})")
    b.screenshot(SHOTS / "rehearsal_2_s2.png")
    new_chat(b)

    ask(b, "Is there a job as an astronaut in Mechelen?", "S4")
    answer = last_answer(b)
    check(count(b, ".msg:last-child .job") == 0, "S4: no vacancy card is shown (nothing is invented)")
    check(len(answer) > 20 and "could not verify" not in answer, f"S4: it says honestly that nothing was found ({answer[:100]!r})")
    b.screenshot(SHOTS / "rehearsal_2_s4.png")
    check(not b.problems, f"no console errors or exceptions {b.problems or ''}")


def part3(b: Browser) -> None:
    b.goto(f"http://127.0.0.1:{PORT}/", wait=3)
    wait_ready(b)
    tab_button(b, "Jobs")
    check(b.wait_for("document.querySelectorAll('.cards .job').length > 0", timeout=60), "Jobs: opening the tab shows vacancies")
    set_value(b, "select[aria-label='Type of work']", "internship", "change")
    b.js("document.querySelector('.filters input[type=checkbox]').click()")
    b.pump(0.3)
    t0 = time.perf_counter()
    click(b, ".filters .btn.primary", "Search")
    check(b.wait_for("document.querySelectorAll('.cards .score').length > 0", timeout=300), "Jobs: 'Match with my CV' adds a score to the cards")
    print(f"      matching took {time.perf_counter() - t0:.0f} s")
    check(count(b, ".cards .job") >= 1, "Jobs: the internship filter returns vacancies")
    b.screenshot(SHOTS / "rehearsal_3_jobs.png")

    click(b, ".cards .job .btn", "Letter")
    check(count(b, ".modal") == 1, "Jobs: the Letter button opens the dialog")
    t0 = time.perf_counter()
    click(b, ".modal .btn.primary", "Write the letter")
    ok = b.wait_for("!!document.querySelector('.letter-text')", timeout=420)
    secs = time.perf_counter() - t0
    check(ok, f"Jobs: the cover letter is written (took {secs:.0f} s; keep talking while it writes)")
    letter = text(b, ".letter-text")
    words = len(letter.split())
    check(60 <= words <= 220, f"Jobs: the letter has a sensible length ({words} words)")
    check("[" not in letter and "Your Name" not in letter, "Jobs: the letter has no placeholders")
    b.screenshot(SHOTS / "rehearsal_3_letter.png")
    click(b, ".modal .btn", "Close")

    click(b, ".cards .job .btn.primary")
    b.pump(1)
    tab_button(b, "Tracker")
    check(b.wait_for("document.querySelectorAll('[data-status=interested] .job').length === 1", timeout=20), "Tracker: the saved vacancy is in 'Interested'")
    b.js("(() => { const s = document.querySelector('[data-status=interested] .job select'); s.value = 'applied'; s.dispatchEvent(new Event('change', {bubbles: true})); })()")
    check(b.wait_for("document.querySelectorAll('[data-status=applied] .job').length === 1", timeout=20), "Tracker: the card moves to 'Applied'")
    b.screenshot(SHOTS / "rehearsal_3_tracker.png")
    check(not b.problems, f"no console errors or exceptions {b.problems or ''}")


def part4(b: Browser) -> None:
    b.goto(f"http://127.0.0.1:{PORT}/", wait=3)
    wait_ready(b)
    tab_button(b, "Map")
    check(b.wait_for("document.querySelectorAll('.leaflet-interactive, .marker-cluster').length > 0", timeout=60), "Map: vacancies appear as pins or clusters")
    check("on the map" in text(b, ".maptab .resultbar"), f"Map: {text(b, '.maptab .resultbar')[:60]!r}")
    b.pump(3)
    b.screenshot(SHOTS / "rehearsal_4_map.png")

    tab_button(b, "Chat")
    ask(b, "How many hours can a student work in Belgium?", "Knowledge question")
    names = chips(b)
    answer = last_answer(b)
    check("search_knowledge" in names, f"Knowledge: the agent looked it up with search_knowledge (got {names})")
    check("650" in answer, f"Knowledge: the answer contains the documented limit of 650 hours ({answer[:120]!r})")
    b.screenshot(SHOTS / "rehearsal_4_knowledge.png")

    tab_button(b, "Jobs")
    b.wait_for("document.querySelectorAll('.cards .job').length > 0", timeout=60)
    set_value(b, "select[aria-label='Type of work']", "student", "change")
    b.pump(0.3)
    click(b, ".watch summary")
    click(b, ".watch .btn.primary")
    check(b.wait_for("document.querySelectorAll('.saved-searches li').length === 1", timeout=60), "Watchlist: the search is saved")
    click(b, ".saved-searches .btn", "Check")
    check(b.wait_for("document.querySelector('.watch').innerText.includes('Nothing new since the last check')", timeout=60), "Watchlist: a check right after saving reports nothing new")

    # plan B on stage: replay of a recorded real run, clearly labelled
    b.goto(f"http://127.0.0.1:{PORT}/?demo=1", wait=3)                # the hidden plan B: the page with ?demo=1
    wait_ready(b)
    click(b, ".composer button", "Demo")
    check(count(b, ".demo-row") == 4, "Demo: the panel lists the four scenarios")
    enabled = b.js("[...document.querySelectorAll('.demo-row')].map(r => !r.querySelectorAll('.btn')[1].disabled)")
    check(enabled == [True, True, True, True], f"Demo: every scenario has a recording to replay ({enabled})")
    b.js("document.querySelectorAll('.demo-row')[0].querySelectorAll('.btn')[1].click()")
    check(b.wait_for("!!document.querySelector('.replay-badge')", timeout=30), "Demo: the replay shows the REPLAY label")
    check(b.wait_for("!!document.querySelector('.send') && document.querySelectorAll('.job').length > 0", timeout=180), "Demo: the replay finishes and shows the vacancy cards")
    check("REPLAY" in text(b, ".replay-badge") and "qwen2.5:7b" in text(b, ".replay-badge"), f"Demo: the label names the model ({text(b, '.replay-badge')[:90]!r})")
    answer = last_answer(b)
    check("could not verify" not in answer and len(answer) > 40, f"Demo: the recorded S1 answer is a real answer ({answer[:80]!r})")
    b.screenshot(SHOTS / "rehearsal_4_replay.png")
    check(not b.problems, f"no console errors or exceptions {b.problems or ''}")


PARTS = {1: part1, 2: part2, 3: part3, 4: part4}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--part", type=int, choices=sorted(PARTS), required=True)
    args = parser.parse_args()
    SHOTS.mkdir(parents=True, exist_ok=True)
    print(f"Rehearsal part {args.part}: real model, temporary copy of the database, no Adzuna.")
    server, work = start_real_server()
    browser = None
    try:
        browser = Browser(port=9350 + args.part, width=1280, height=900)
        PARTS[args.part](browser)
    except Exception as e:                                           # a crashed step is a finding, not a reason to hide the others
        check(False, f"the rehearsal step crashed: {type(e).__name__}: {e}")
    finally:
        if browser:
            browser.close()
        server.terminate()
        shutil.rmtree(work, ignore_errors=True)
    failed = [what for ok, what in results if not ok]
    print(f"\n{len(results) - len(failed)}/{len(results)} checks passed.")
    for what in failed:
        print("  FAILED:", what)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
