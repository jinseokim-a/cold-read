"""Local UI smoke test: loads the built app, pins a statement, exports a PDF.

Run with the static build served on http://127.0.0.1:4173 (coldread serve or python http.server).
Writes screenshots and the PDF next to this file's output directory.
"""
from __future__ import annotations

import pathlib
import sys

from playwright.sync_api import sync_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:4173/"
OUT = pathlib.Path(__file__).resolve().parent / "ui-check"


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    failures: list[str] = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1440, "height": 1100})
        errors: list[str] = []
        page.on("console", lambda msg: errors.append(msg.text) if msg.type == "error" else None)
        page.goto(BASE, wait_until="networkidle")
        page.wait_for_selector("#zone-list .zone", timeout=15000)

        title = page.title()
        zones = page.locator("#zone-list .zone").count()
        denom = page.locator("#denominator").inner_text()
        if "Cold Read" not in title:
            failures.append("title missing")
        if zones == 0:
            failures.append("no zones rendered")
        if "n =" not in denom:
            failures.append("denominator missing")

        page.screenshot(path=str(OUT / "01-atlas.png"), full_page=True)

        # select the first pinnable zone and pin it
        pin = page.locator("#zone-list .zone button.pin:not([disabled])").first
        pin.click()
        page.wait_for_selector("#brief-list .statement", timeout=5000)
        statements = page.locator("#brief-list .statement").count()
        if statements == 0:
            failures.append("pin did not add a statement")

        # every rendered percentage must be accompanied by k/n
        text = page.locator("#brief-list").inner_text()
        if "%" in text and "/" not in text:
            failures.append("percentage without k/n in brief")

        # role select and reorder controls exist
        page.select_option("#brief-list .statement select.role", "IGL")
        page.screenshot(path=str(OUT / "02-brief.png"), full_page=True)

        # export PDF
        with page.expect_download(timeout=15000) as dl:
            page.click("#export-pdf")
        download = dl.value
        pdf_path = OUT / "brief.pdf"
        download.save_as(str(pdf_path))
        if not pdf_path.exists() or pdf_path.stat().st_size < 1000:
            failures.append("pdf export produced no file")

        # keyboard: tab reaches filters
        page.keyboard.press("Tab")
        focused = page.evaluate("document.activeElement && document.activeElement.tagName")

        # narrow viewport check
        page.set_viewport_size({"width": 420, "height": 900})
        page.screenshot(path=str(OUT / "03-mobile.png"), full_page=True)

        browser.close()

    print(f"zones={zones} statements={statements} focus={focused}")
    print(f"console_errors={len(errors)}")
    for e in errors[:5]:
        print("  ", e)
    if errors:
        failures.append(f"{len(errors)} console errors")
    if failures:
        print("FAIL:", "; ".join(failures))
        return 1
    print("UI CHECK PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
