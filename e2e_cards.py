# /// script
# requires-python = ">=3.13"
# dependencies = ["playwright>=1.55,<2"]
# ///
"""Drive the card details in a real browser: open, Esc, Close, Back, keyboard and a shared link.

Usage: just q-e2e (needs a browser once: uvx playwright install chromium)
Not part of q-check: the gate runs with no browser and no network.
"""

import functools
import http.server
import subprocess
import sys
import tempfile
import threading

from playwright.sync_api import Page, sync_playwright


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args: object) -> None:
        pass


def check(page: Page, base: str) -> None:
    """Open and close the first card's details every way, asserting the dialog and the address."""
    page.goto(base)
    card = page.locator(".tool-card.openable").first
    dialog = card.locator("dialog.quick-look")
    target = f"{base}#{dialog.get_attribute('id')}"

    def expect(url: str, *, opened: bool) -> None:
        page.wait_for_url(url)
        page.wait_for_function("([d, o]) => d.open === o", arg=[dialog.element_handle(), opened])

    card.click(position={"x": 5, "y": 5})
    expect(target, opened=True)
    page.keyboard.press("Escape")
    expect(base, opened=False)
    card.focus()
    page.keyboard.press("Enter")
    expect(target, opened=True)
    page.go_back()
    expect(base, opened=False)
    card.locator("button.quick").click()
    expect(target, opened=True)
    dialog.locator('[command="close"]').click()
    expect(base, opened=False)
    # A shared link: closing must stay on the page, not go back to where the reader came from.
    for close in ("Escape", "button"):
        page.goto("about:blank")
        page.goto(target)
        expect(target, opened=True)
        if close == "Escape":
            page.keyboard.press("Escape")
        else:
            dialog.locator('[command="close"]').click()
        expect(base, opened=False)


def main() -> None:
    with tempfile.TemporaryDirectory() as site:
        subprocess.run([sys.executable, "-B", "build.py", "--data", "testdata/data.json", "--out", site], check=True)
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=site))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            for width in (1280, 390):
                page = browser.new_page(viewport={"width": width, "height": 900})
                check(page, f"http://127.0.0.1:{server.server_port}/")
                page.close()
            browser.close()
        server.shutdown()
    print("e2e: card details ok at 1280 and 390 px")


if __name__ == "__main__":
    main()
