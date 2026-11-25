"""End-to-end browser test (Playwright + installed Edge).

Drives the real UI: creates a habit, records it in the Daily Tracker, and
verifies that Dashboard, Analytics and Reports pick up the change.

Run:  python scripts/e2e_smoke.py     (app must be running on :5000)
"""

import json
import sys
import urllib.request

from playwright.sync_api import sync_playwright

BASE = "http://127.0.0.1:5000"
EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"

console_errors = []
page_errors = []


def http(path, method="GET", body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(
        BASE + path,
        data=data,
        method=method,
        headers={"Content-Type": "application/json"} if data else {},
    )
    with urllib.request.urlopen(req) as resp:
        raw = resp.read()
        try:
            return resp.status, json.loads(raw or b"{}")
        except ValueError:
            return resp.status, raw


def check(label, condition, detail=""):
    status = "PASS" if condition else "FAIL"
    print(f"[{status}] {label}{(' - ' + str(detail)) if detail else ''}")
    if not condition:
        check.failures.append(label)


check.failures = []


def main():
    # Start from a clean slate so the empty state is exercised.
    http("/api/settings/reset", "POST", {"confirm": True})

    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="msedge", headless=True)
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        page.on(
            "console",
            lambda m: console_errors.append(m.text)
            if m.type == "error"
            else None,
        )
        page.on("pageerror", lambda e: page_errors.append(str(e)))

        # --- 1. Dashboard empty state -----------------------------------
        page.goto(BASE + "/")
        page.wait_for_load_state("networkidle")
        check(
            "dashboard shows onboarding empty state",
            page.locator("text=Welcome to ActionLog").count() > 0,
        )

        # --- 2. Create a habit through the UI ---------------------------
        page.click("text=Create your first habit")
        page.wait_for_selector("#habitModal.open, #newHabitBtn")
        page.click("#newHabitBtn")
        page.wait_for_selector("#habitModal.open")
        page.fill("#fName", "E2E Study Python")
        page.select_option("#fType", "duration")
        page.fill("#fTarget", "60")
        page.fill("#fUnit", "minutes")
        page.click("#habitForm button[type=submit]")
        page.wait_for_selector("#habitModal.open", state="detached")
        page.wait_for_selector("text=E2E Study Python")
        check("habit created and listed", True)

        # --- 3. Record it in the Daily Tracker --------------------------
        page.goto(BASE + "/tracker")
        page.wait_for_selector(".habit-row")
        row = page.locator(".habit-row", has_text="E2E Study Python")
        check("tracker shows the habit", row.count() > 0)
        row.locator('button[data-status="completed"]').click()
        page.wait_for_selector(".habit-row.status-completed")
        check(
            "record marks completed without page reload",
            row.locator(".badge.completed").count() > 0,
        )

        # Partial value entry for a second habit type.
        page.goto(BASE + "/habits")
        page.click("#newHabitBtn")
        page.wait_for_selector("#habitModal.open")
        page.fill("#fName", "E2E Journal")
        page.click("#habitForm button[type=submit]")
        page.wait_for_selector("#habitModal.open", state="detached")

        page.goto(BASE + "/tracker")
        page.wait_for_selector(".habit-row")
        page.locator(
            '.habit-row:has-text("E2E Journal") button[data-status="not_completed"]'
        ).click()
        page.wait_for_selector('.habit-row:has-text("E2E Journal").status-not_completed')
        check("second habit recorded as not completed", True)

        # --- 4. Dashboard reflects the records --------------------------
        page.goto(BASE + "/")
        page.wait_for_selector("#statGrid .stat .value")
        page.wait_for_function(
            "() => document.querySelector('#statGrid').innerText.includes('50')"
        )
        dash_text = page.locator("#statGrid").inner_text()
        check("dashboard completion rate = 50%", "50" in dash_text, dash_text.split("\n")[2:5])
        check(
            "dashboard trend chart rendered",
            page.locator("#trendChart").count() > 0,
        )
        check(
            "heatmap cells rendered",
            page.locator(".hm-cell").count() > 20,
            f"{page.locator('.hm-cell').count()} cells",
        )
        check(
            "recent activity lists both records",
            page.locator("#recentList tbody tr").count() == 2,
        )

        # --- 5. Analytics ------------------------------------------------
        page.goto(BASE + "/analytics?period=today")
        page.wait_for_selector("#statGrid .stat .value")
        page.wait_for_function(
            "() => document.querySelector('#statGrid').innerText.includes('%')"
        )
        analytics_text = page.locator("#statGrid").inner_text()
        check(
            "analytics shows 50% for today",
            "50" in analytics_text,
            analytics_text.replace("\n", " ")[:120],
        )

        # Switch period: last 7 days must update the label and charts.
        page.click('#periodTabs button[data-period="last_7_days"]')
        page.wait_for_function(
            "() => document.querySelector('#periodLabel').innerText.includes('Last 7 days')"
        )
        check("period filter updates (last 7 days)", True)
        check(
            "seven chart canvases present",
            page.locator("canvas").count() >= 7,
            f"{page.locator('canvas').count()} canvases",
        )

        # --- 6. Reports --------------------------------------------------
        page.goto(BASE + "/reports?period=today")
        page.wait_for_selector("#reportRoot .stat .value")
        report_text = page.locator("#reportRoot").inner_text()
        check("report renders headline numbers", "50" in report_text)
        check(
            "report lists observable trends",
            page.locator(".trend-list li").count() > 0,
        )
        check("report trend chart present", page.locator("#reportTrend").count() > 0)

        # CSV export link resolves.
        resp = page.request.get(BASE + "/reports/export.csv?period=today")
        check(
            "CSV export works",
            resp.status == 200 and b"date,habit" in resp.body(),
        )

        # --- 7. Habits management archive -------------------------------
        page.goto(BASE + "/habits")
        page.wait_for_selector("text=E2E Study Python")
        page.locator('.card:has-text("E2E Study Python") button[data-archive]').click()
        page.wait_for_selector("text=Habit archived.", timeout=4000)
        check("archive action works", True)

        # --- 8. Dark theme ------------------------------------------------
        page.click("#themeToggle")
        theme = page.evaluate("document.documentElement.getAttribute('data-theme')")
        check("dark theme toggles", theme == "dark", theme)
        page.click("#themeToggle")

        # --- 9. Mobile layout --------------------------------------------
        mobile = browser.new_page(viewport={"width": 390, "height": 844})
        mobile.on(
            "pageerror", lambda e: page_errors.append("mobile: " + str(e))
        )
        mobile.goto(BASE + "/")
        mobile.wait_for_load_state("networkidle")
        sidebar_visible = mobile.locator("#sidebar").bounding_box()
        check(
            "mobile: sidebar hidden until menu pressed",
            sidebar_visible is None or sidebar_visible["x"] < 0,
            sidebar_visible,
        )
        mobile.click("#menuBtn")
        mobile.wait_for_timeout(300)
        box = mobile.locator("#sidebar").bounding_box()
        check("mobile: menu opens sidebar", box and box["x"] >= 0, box)
        mobile.close()

        browser.close()

    # --- Console / page errors ------------------------------------------
    real_errors = [
        e
        for e in console_errors + page_errors
        if "favicon" not in e.lower() and "net::ERR" not in e
    ]
    check("no JavaScript errors in console", not real_errors, real_errors[:5])

    print()
    if check.failures:
        print(f"{len(check.failures)} check(s) FAILED")
        return 1
    print("All end-to-end checks passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
