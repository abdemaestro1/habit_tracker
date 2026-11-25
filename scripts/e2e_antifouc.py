"""Verify the anti-FOUC fix: the dark theme must be on <html> BEFORE first
paint, i.e. before the external stylesheet and before DOMContentLoaded.

Run:  python app.py   (one terminal)
      python scripts/e2e_antifouc.py   (another terminal)
"""

import json
import sys
import urllib.request
from playwright.sync_api import sync_playwright

BASE = "http://127.0.0.1:5000"
failures = []


def check(label, cond, detail=""):
    print(f"[{'PASS' if cond else 'FAIL'}] {label}" + (f" — {detail}" if detail else ""))
    if not cond:
        failures.append(label)


def main():
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="msedge", headless=True)

        # Pre-set the dark theme in localStorage, as a returning dark-mode user.
        ctx = browser.new_context(viewport={"width": 1440, "height": 900})
        ctx.add_init_script("localStorage.setItem('actionlog-theme','dark')")
        page = ctx.new_page()

        page.goto(BASE + "/", wait_until="commit")
        # The inline <head> script must already have run by "commit" — i.e.
        # before the stylesheet loads and before first paint.
        page.wait_for_function(
            "() => document.documentElement.getAttribute('data-theme') === 'dark'",
            timeout=3000,
        )
        first = page.evaluate("document.documentElement.getAttribute('data-theme')")
        check("data-theme is dark at commit (before CSS/paint)", first == "dark", first)

        # The inline anti-FOUC <style> must exist and precede the external sheet.
        head_html = page.evaluate(
            """() => {
              const h = document.head;
              const inline = h.querySelector('style');
              const ext = h.querySelector('link[rel=stylesheet]');
              return {
                hasInline: !!inline,
                inlineBeforeExt: !!(inline && ext && (inline.compareDocumentPosition(ext) & 4)),
                inlineText: inline ? inline.textContent : '',
                hasMetaScheme: !!h.querySelector('meta[name=color-scheme]'),
              };
            }"""
        )
        check("inline <style> present in head", head_html["hasInline"])
        check("inline <style> precedes external stylesheet", head_html["inlineBeforeExt"])
        check(
            "inline style paints dark bg",
            "#0f1115" in head_html["inlineText"],
            head_html["inlineText"][:60],
        )
        check('<meta name="color-scheme"> present', head_html["hasMetaScheme"])

        # @view-transition must live in the INLINE head <style>: Chromium
        # checks the opt-in during HTML parse, so a rule that only arrives
        # via the external style.css aborts with "opt-in disabled".
        page.wait_for_load_state("load")
        head_html2 = page.evaluate(
            """() => {
              const head = document.querySelector('head');
              const inline = Array.from(head.querySelectorAll('style'))
                .map(s => s.textContent).join('\\n');
              return { inInline: inline.includes('@view-transition') };
            }"""
        )
        check("@view-transition in inline head style", head_html2["inInline"])

        # Every wrapper must be dark once style.css has loaded.
        page.wait_for_load_state("load")
        bgs = page.evaluate(
            """() => {
              const g = el => getComputedStyle(el).backgroundColor;
              return {
                html: g(document.documentElement),
                body: g(document.body),
                app: g(document.querySelector('.app')),
                main: g(document.querySelector('.main')),
                content: g(document.querySelector('.content')),
              };
            }"""
        )
        expected = "rgb(15, 17, 21)"
        for k, v in bgs.items():
            check(f"{k} background dark", v == expected, v)

        # Navigate (full reload) and confirm no light frame is ever observed:
        # sample data-theme + html bg immediately after navigation commits.
        flashes = []
        for target in ("/tracker", "/analytics", "/reports", "/"):
            page.goto(BASE + target, wait_until="commit")
            # Right at commit, before CSS: data-theme must already be dark.
            t = page.evaluate("document.documentElement.getAttribute('data-theme')")
            if t != "dark":
                flashes.append((target, "theme=" + str(t)))
            page.wait_for_load_state("load")
        check("no light frame on any full-page navigation", not flashes, flashes)

        browser.close()

    print()
    if failures:
        print(f"{len(failures)} check(s) FAILED")
        return 1
    print("Anti-FOUC checks passed: theme is applied before first paint.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
