"""Verify target identity after a reorder and the native keyboard flag path."""
import os
import sqlite3
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.request import urlopen

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
URL = "http://127.0.0.1:18290"


def test():
    with tempfile.TemporaryDirectory() as tmp:
        db = Path(tmp) / "identity.db"
        env = {**os.environ, "FEEDBACK_DB": str(db), "FEEDBACK_PORT": "18290",
               "FEEDBACK_REPORT_AI": "0", "FEEDBACK_LOCAL_ASR": "0",
               "FEEDBACK_VISUAL_SELECTION": "1"}
        server = subprocess.Popen([sys.executable, str(ROOT / "backend/server.py")], env=env)
        try:
            for _ in range(50):
                try:
                    with urlopen(URL + "/api/report-assist", timeout=.5):
                        break
                except OSError:
                    time.sleep(.15)
            else:
                raise RuntimeError("Server not ready")
            with sync_playwright() as pw:
                options = {"headless": True, "args": ["--no-sandbox"]}
                if os.getenv("CHROMIUM_PATH"):
                    options["executable_path"] = os.environ["CHROMIUM_PATH"]
                browser = pw.chromium.launch(**options)
                page = browser.new_page(viewport={"width": 393, "height": 852})
                page.set_default_timeout(8000)
                errors = []
                page.on("pageerror", lambda error: errors.append(str(error)))
                page.goto(URL)
                launcher = page.get_by_role("button", name="Feedback", exact=True)
                launcher.wait_for()
                page.get_by_role("button", name="Recommendations").click()
                composer = page.locator("report-composer dialog")

                def submit(message):
                    composer.wait_for()
                    page.locator("report-composer textarea").fill(message)
                    page.locator("report-composer button[type=submit]").click()
                    composer.wait_for(state="hidden")

                def select(track, message):
                    heading = page.get_by_role("heading", name=track, exact=True)
                    heading.scroll_into_view_if_needed()
                    box = heading.bounding_box()
                    launcher.click()
                    page.mouse.click(box["x"]+12, box["y"]+8)
                    submit(message)

                select("Evening Tide", "Evening Tide before reordering.")
                page.locator("#music .grid").evaluate("(grid) => grid.append(grid.firstElementChild)")
                select("Evening Tide", "Evening Tide after reordering.")
                select("Silent Shore", "Silent Shore in the first position.")
                # Same registered ID from an optional, labeled native flag.
                assert page.get_by_role("button", name="Give feedback on Evening Tide").count() == 1
                # Navigate by Tab, not a synthetic click or programmatic focus on the flag.
                page.get_by_role("button", name="Recommendations").focus()
                for _ in range(20):
                    page.keyboard.press("Tab")
                    if page.evaluate("document.activeElement.getAttribute('aria-label')") == "Give feedback on Evening Tide":
                        break
                else:
                    raise AssertionError("Flag not reachable by Tab")
                page.keyboard.press("Enter")
                submit("Evening Tide via the keyboard-accessible flag.")
                assert not errors, errors
                browser.close()
            with sqlite3.connect(db) as con:
                rows = con.execute("""SELECT r.id,r.component_id,r.instance_id,r.body,t.selector,t.anchor
                    FROM reports r LEFT JOIN report_targets t ON t.id=r.id ORDER BY r.created_at""").fetchall()
                assert len(rows) == 4 and len({row[0] for row in rows}) == 4, rows
                first, moved, other, flag = rows
                assert [row[1] for row in rows] == ["music.track-1", "music.track-1", "music.track-2", "music.track-1"], rows
                assert first[2] == moved[2] == flag[2] == "track-1"
                assert other[2] == "track-2"
                assert first[4] != moved[4] and first[4] == other[4], rows
                assert first[5] == moved[5] == "music.track-1" and other[5] == "music.track-2"
                assert flag[4] is None and flag[5] is None
                assert con.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
                print("PASS: four reports, stable business ID after reorder, distinct track at old slot, keyboard flag shares identity, SQLite integrity")
        finally:
            server.terminate()
            server.wait(timeout=5)


if __name__ == "__main__":
    test()
