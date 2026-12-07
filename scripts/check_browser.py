"""Exercise the standalone export in offline Chromium using optional Playwright tooling."""

from pathlib import Path


def verify(browser, url):
    from playwright.sync_api import expect

    errors = []
    for layout in ("website", "desktop phone preview", "phone viewport"):
        mobile = layout == "phone viewport"
        phone = layout != "website"
        context = browser.new_context(
            viewport={"width": 390 if mobile else 1280, "height": 844 if mobile else 900},
            has_touch=mobile,
            is_mobile=mobile,
            color_scheme="light",
            offline=True,
        )
        try:
            page = context.new_page()
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.on("console", lambda msg: errors.append(msg.text) if msg.type == "error" else None)
            page.on(
                "request",
                lambda req: errors.append(req.url) if req.url.startswith(("http:", "https:")) else None,
            )
            page.goto(url)
            expect(page.locator("#coverage")).to_contain_text("Offline selection")
            if layout == "desktop phone preview":
                page.locator("#mode").click()
            for dark in (False, True):
                expect(page.locator("#theme")).to_have_text("Light theme" if dark else "Dark theme")
                expect(page.locator("body")).to_have_css("color-scheme", "dark" if dark else "light")
                for section in ("home", "grades", "top", "find", "details", "about"):
                    tab = page.locator(f'nav a[href="#{section}"]')
                    if mobile:
                        tab.tap()
                    else:
                        tab.click()
                    expect(page.locator(f"#{section}")).to_be_visible()
                    expect(page.locator("main section:visible")).to_have_count(1 if phone else 6)
                    if phone:
                        # The bottom bar must be reachable without scrolling to the end of the tab.
                        assert page.locator("nav").evaluate("""nav => {
                            const rect = nav.getBoundingClientRect();
                            const canvas = nav.closest('.canvas').getBoundingClientRect();
                            return Math.abs(rect.bottom - Math.min(innerHeight, canvas.bottom)) <= 2;
                        }"""), (layout, section, "bottom navigation")
                page.locator('nav a[href="#find"]').click()
                page.locator("#city").fill("Boston, US")
                expect(page.locator("#location-message")).to_contain_text("Distances from Boston")
                trial = page.locator("#results details[data-trial]").first
                trial.locator("summary").first.click()
                expect(trial.locator('a[href^="mailto:"]')).to_be_visible()
                page.locator("#city").fill("")
                page.locator("#theme").click()
            page.locator('nav a[href="#details"]').click()
            age = page.locator('#personal [name="age"]')
            age.fill("65")
            page.get_by_role("button", name="Save details").click()
            expect(page.locator("#details-status")).to_contain_text("Saved on this device")
            page.reload()
            expect(age).to_have_value("65")
            expect(page.locator("#age")).to_have_value("65")
            page.get_by_role("button", name="Clear details").click()
            page.reload()
            expect(age).to_have_value("")
            expect(page.locator("#age")).to_have_value("")
            print(f"{layout} passed in both themes", flush=True)
        finally:
            context.close()
    assert not errors, errors


def main():
    from playwright.sync_api import sync_playwright

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            verify(browser, Path("dist/pd-navigator.html").resolve().as_uri())
        finally:
            browser.close()


if __name__ == "__main__":
    main()
