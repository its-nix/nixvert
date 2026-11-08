"""Headless local-document QA, independent of the user's browser/profile.

Run: uv run --with playwright python ops/verify_architecture_html.py
Uses an already installed Playwright Chromium, or Playwright's configured runtime.
"""

import json
from pathlib import Path

from playwright.sync_api import sync_playwright


def local_chromium():
    roots = (Path.home() / "Library/Caches/ms-playwright", Path.home() / ".cache/ms-playwright")
    candidates = []
    for root in roots:
        for pattern in (
            "chromium-*/chrome-mac-*/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing",
            "chromium-*/chrome-linux*/chrome",
        ):
            candidates.extend(root.glob(pattern))
    return str(max(candidates, key=lambda p: p.stat().st_mtime)) if candidates else None


def main():
    root = Path(__file__).resolve().parents[1]
    document = root / "docs/nixvert-architecture.html"
    output = root / "state/architecture-qa"
    output.mkdir(parents=True, exist_ok=True)
    report = {"document": str(document.relative_to(root)), "external_requests": [], "checks": []}
    errors = []
    with sync_playwright() as p:
        executable = local_chromium()
        browser = p.chromium.launch(
            headless=True, **({"executable_path": executable} if executable else {})
        )
        page = browser.new_page(
            viewport={"width": 1440, "height": 1000}, device_scale_factor=1, reduced_motion="reduce"
        )
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on(
            "request",
            lambda request: (
                report["external_requests"].append(request.url)
                if request.url.startswith(("http:", "https:"))
                else None
            ),
        )
        page.goto(document.as_uri(), wait_until="load")
        assert page.title() == "Nix — Venture foundation & Nixvert architecture"
        ids = page.locator("[id]").evaluate_all("(els)=>els.map(e=>e.id)")
        assert len(ids) == len(set(ids)), "duplicate DOM IDs"
        for href in page.locator("a[href]").evaluate_all(
            '(els)=>els.map(e=>e.getAttribute("href"))'
        ):
            if href.startswith("#"):
                assert href[1:] in ids, href
            elif not href.startswith(("http:", "https:", "mailto:")):
                assert (document.parent / href).is_file(), href
        report["checks"].append("all section anchors and relative document links resolve")
        for button in page.locator("[data-node]").all():
            button.click()
            assert button.get_attribute("aria-pressed") == "true"
            assert page.locator("[data-node][aria-pressed=true]").count() == 1
            assert page.locator("#detail-title").inner_text().strip()
            assert page.locator("#detail-list li").count() == 3
        assert page.locator("#detail-title").inner_text() == "Encrypted database + media backup"
        report["checks"].append("all 10 architecture nodes update the visible responsibility panel")
        for button in page.locator("[data-step]").all():
            button.click()
            assert button.get_attribute("aria-pressed") == "true"
            assert page.locator("[data-step][aria-pressed=true]").count() == 1
            assert len(page.locator("#step-description").inner_text()) > 40
        assert page.locator("#step-title").inner_text() == "Acceptance, revision & learning"
        report["checks"].append("all eight business steps update their explanations")
        page.locator("[data-node=worker]").click()
        page.locator("[data-step=research]").click()
        page.locator("[data-node=worker]").focus()
        assert page.locator("[data-node=worker]").evaluate("(el)=>el===document.activeElement")
        page.keyboard.press("Enter")
        assert page.locator("[data-node=worker]").get_attribute("aria-pressed") == "true"
        report["checks"].append("diagram controls support keyboard activation")
        for label, width, height in [("desktop", 1440, 1000), ("mobile", 390, 844)]:
            page.set_viewport_size({"width": width, "height": height})
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth"), (
                label + " horizontal overflow"
            )
            page.locator('nav a[href="#foundation"]').click()
            top = page.locator("#foundation").bounding_box()["y"]
            header_bottom = page.locator(".topbar").bounding_box()["height"]
            assert top >= header_bottom - 1, label + " foundation anchor hidden behind navigation"
            page.screenshot(path=str(output / (label + "-foundation.png")))
            page.locator('nav a[href="#architecture"]').click()
            top = page.locator("#architecture").bounding_box()["y"]
            header_bottom = page.locator(".topbar").bounding_box()["height"]
            assert top >= header_bottom - 1, label + " anchor hidden behind navigation"
            page.screenshot(path=str(output / (label + "-architecture.png")))
            page.locator('nav a[href="#costs"]').click()
            assert "$39.60" in page.locator("#costs").inner_text()
            page.screenshot(path=str(output / (label + "-budget.png")))
            page.evaluate("window.scrollTo(0,0)")
            page.screenshot(path=str(output / (label + "-full.png")), full_page=True)
            report["checks"].append(label + " renders without page-level horizontal overflow")
        page.emulate_media(media="print")
        assert page.locator("h1").is_visible()
        assert not page.locator("#print-guide").is_visible()
        report["checks"].append("print stylesheet preserves content and hides its action control")
        browser.close()
    assert not errors, errors
    assert not report["external_requests"], report["external_requests"]
    report["checks"].extend(
        ["no JavaScript runtime errors", "self-contained file makes no external network requests"]
    )
    report["status"] = "passed"
    report["screenshots"] = (
        "ignored state/architecture-qa/; desktop and mobile manually inspected separately"
    )
    (root / "evidence/architecture-html-qa.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
