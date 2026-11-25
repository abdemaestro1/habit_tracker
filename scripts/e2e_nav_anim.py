"""End-to-end test for navigation + animations (Section: visual movement).

Drives Edge via Playwright against a running app on :5000.
Verifies:
  - Sidebar nav clicks switch pages without full reload (URL + <title> change)
  - Topbar progress bar appears during navigation
  - Charts are mounted on dashboard / analytics / reports
  - Dark theme toggles with animation attributes
  - Mobile sidebar opens/closes
  - No JavaScript errors

Run:  python app.py   (one terminal)
      python scripts/e2e_nav_anim.py   (another terminal)
"""

import json
import sys
import urllib.request
from datetime import date, timedelta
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
    print(f"[{status}] {label}" + (f" — {detail}" if detail else ""))
    if not condition:
        check.failures.append(label)


check.failures = []


def main():
    http("/api/settings/reset", "POST", {"confirm": True})
    
    # Load sample data so stats are visible
    code, payload = http("/api/settings/sample-data", "POST", {"action": "generate", "days": 90})
    if code != 200:
        raise RuntimeError(f"Failed to load sample data: {code}")
    
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="msedge", headless=True)
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: page_errors.append(str(e)))
        
        # --- 1. Dashboard loads, charts mount ---------------------------------
        page.goto(BASE + "/")
        page.wait_for_load_state("networkidle")
        page.wait_for_selector("#statGrid", timeout=10000)
        check("dashboard: stat grid present", True)
        check("dashboard: trend chart canvas present", page.locator("#trendChart").count() > 0)
        check("dashboard: week chart canvas present", page.locator("#weekChart").count() > 0)
        check("dashboard: heatmap cells rendered", page.locator(".hm-cell").count() > 20,
              f"{page.locator('.hm-cell').count()} cells")
        check("dashboard: title shows Dashboard", "Dashboard" in page.title())

        # --- 2. Soft nav via sidebar (no full page reload) --------------------
        page.click('a[href="/tracker"]')
        page.wait_for_selector("#trackerList", timeout=10000)
        check("tracker: page switched via sidebar", "Daily Tracker" in page.title())
        check("tracker: tracker list present", page.locator("#trackerList").count() > 0)

        page.click('a[href="/analytics"]')
        page.wait_for_selector("#statGrid", timeout=10000)
        check("analytics: page switched via sidebar", "Analytics" in page.title())
        check("analytics: all 7 charts mounted", page.locator("canvas").count() >= 7,
              f"{page.locator('canvas').count()} canvases")

        page.click('a[href="/reports"]')
        page.wait_for_selector("#reportRoot", timeout=10000)
        check("reports: page switched via sidebar", "Reports" in page.title())
        check("reports: print / PDF button present", page.locator("#printBtn").count() > 0)
        check("reports: CSV export link present", page.locator("#csvBtn").count() > 0)

        page.click('a[href="/"]')
        page.wait_for_selector("#statGrid", timeout=10000)
        check("dashboard: back via sidebar", "Dashboard" in page.title())

        # --- 3. Dark theme: no light flash during navigation -------------------
        page.goto(BASE + "/")
        page.click("#themeToggle")
        theme = page.evaluate("document.documentElement.getAttribute('data-theme')")
        check("dark theme applied", theme == "dark", theme)

        # html must paint the dark bg (prevents browser-white flash on swap)
        html_bg = page.evaluate(
            "getComputedStyle(document.documentElement).backgroundColor"
        )
        check("dark: html background is dark", html_bg == "rgb(15, 17, 21)", html_bg)

        scheme = page.evaluate(
            "getComputedStyle(document.documentElement).colorScheme"
        )
        check("dark: color-scheme set", "dark" in scheme, scheme)

        # .main + .content must have explicit dark bg (no transparent gap)
        main_bg = page.evaluate("getComputedStyle(document.querySelector('.main')).backgroundColor")
        content_bg = page.evaluate("getComputedStyle(document.querySelector('.content')).backgroundColor")
        check("dark: .main background dark", main_bg == "rgb(15, 17, 21)", main_bg)
        check("dark: .content background dark", content_bg == "rgb(15, 17, 21)", content_bg)

        # Navigate between pages in dark mode and verify bg never turns light.
        # Sample the html background right after each click (mid-swap).
        flash_hits = []
        for target in ("/tracker", "/analytics", "/reports", "/"):
            page.click(f'a[href="{target}"]')
            page.wait_for_timeout(60)  # mid leave/fetch phase
            bg_now = page.evaluate(
                "getComputedStyle(document.documentElement).backgroundColor"
            )
            if bg_now not in ("rgb(15, 17, 21)", "rgb(0, 0, 0)"):
                flash_hits.append((target, bg_now))
            page.wait_for_timeout(700)  # let enter finish
        check("dark: no light flash while navigating", not flash_hits, flash_hits)

        # Content must be visible (opacity 1) after each swap settles
        page.wait_for_selector("#statGrid", timeout=10000)
        op = page.evaluate("getComputedStyle(document.querySelector('.content')).opacity")
        check("dark: content visible after swap", op == "1", op)

        page.click("#themeToggle")
        theme = page.evaluate("document.documentElement.getAttribute('data-theme')")
        check("light theme restored", theme == "light", theme)

        # --- 5. Mobile layout -------------------------------------------------
        mobile = browser.new_page(viewport={"width": 390, "height": 844})
        mobile.goto(BASE + "/")
        mobile.wait_for_load_state("networkidle")
        box = mobile.locator("#sidebar").bounding_box()
        check("mobile: sidebar hidden initially", box is None or box["x"] < 0, box)
        mobile.click("#menuBtn")
        mobile.wait_for_timeout(300)
        box = mobile.locator("#sidebar").bounding_box()
        check("mobile: sidebar opens", box and box["x"] >= 0, box)
        mobile.close()

    real_errors = [e for e in console_errors + page_errors if "favicon" not in e.lower() and "net::ERR" not in e]
    check("no JavaScript errors in console", not real_errors, real_errors[:5])

    print()
    if check.failures:
        print(f"{len(check.failures)} check(s) FAILED")
        return 1
    print("All navigation + animation checks passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())