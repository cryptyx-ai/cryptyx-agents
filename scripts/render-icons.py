#!/usr/bin/env python3
"""Render the ChatGPT directory icons from the CRYPTYX Level mark masters.

Usage: python3 scripts/render-icons.py

Sources (copied unchanged from the cryptyx repo, public/brand/level/, which matches the
brand book master .claude/skills/brand-book/assets/logo/level/):
  src/plugins/chatgpt/assets-src/app-icon-1024.svg   -> assets/logo.png          (512 x 512)
  src/plugins/chatgpt/assets-src/favicon-16-tile.svg -> assets/composer-icon.png (128 x 128)
The composer icon uses the small-size cut of the mark (heavier bar), drawn for 16-24 px display.

Needs Playwright with Chromium (pip install playwright; playwright install chromium). The PNGs
are committed, so the build itself does not need a browser; re-run this only when the mark changes.
"""

from __future__ import annotations

from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src/plugins/chatgpt/assets-src"
OUT = ROOT / "src/plugins/chatgpt/assets"
ICONS = (("app-icon-1024.svg", "logo.png", 512), ("favicon-16-tile.svg", "composer-icon.png", 128))


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for src, out, px in ICONS:
            svg = (SRC / src).read_text()
            page = browser.new_page(viewport={"width": px, "height": px}, device_scale_factor=1)
            page.set_content(
                "<html><body style='margin:0;background:transparent'>"
                f"<div style='width:{px}px;height:{px}px'>{svg}</div></body></html>"
            )
            page.eval_on_selector("svg", f"e => {{ e.setAttribute('width', {px}); e.setAttribute('height', {px}); }}")
            page.locator("div").screenshot(path=str(OUT / out), omit_background=True)
            page.close()
            print(f"rendered {out} ({px} px)")
        browser.close()


if __name__ == "__main__":
    main()
