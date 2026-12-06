"""Verify the exported file offline in Chromium using optional Playwright tooling."""

from pathlib import Path


def main():
    from playwright.sync_api import sync_playwright

    errors = []
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page(viewport={"width": 1280, "height": 900})
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on("console", lambda message: errors.append(message.text) if message.type == "error" else None)
        page.context.set_offline(True)
        page.goto(Path("dist/pd-navigator.html").resolve().as_uri())
        page.locator("#coverage").filter(has_text="Offline selection").wait_for()
        for layout in ("website", "desktop phone preview", "phone viewport"):
            if layout == "desktop phone preview":
                page.locator("#mode").click()
            elif layout == "phone viewport":
                page.set_viewport_size({"width": 390, "height": 844})
                page.reload()
                page.locator("#coverage").filter(has_text="Offline selection").wait_for()
            for _ in range(2):
                for section in ("home", "grades", "top", "find", "about"):
                    page.locator(f'nav a[href="#{section}"]:visible').first.click()
                    assert page.locator("#" + section).is_visible(), (layout, section)
                page.locator("#theme").click()
            page.locator('nav a[href="#find"]:visible').first.click()
            page.locator("#city").fill("Boston, US")
            page.locator("#location-message").filter(has_text="Distances from Boston").wait_for()
            page.locator("#city").fill("")
        browser.close()
    assert not errors, errors
    print("Desktop, phone preview and mobile viewport passed in both themes with networking disabled.")


if __name__ == "__main__":
    main()
