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
            expect(page.locator("nav .active")).to_have_text("Trials for me")
            expect(page.locator("#top h1")).to_be_in_viewport()
            for dark in (False, True):
                expect(page.locator("#theme")).to_have_text("Light theme" if dark else "Dark theme")
                expect(page.locator("body")).to_have_css("color-scheme", "dark" if dark else "light")
                for section in ("top", "grades", "home", "find", "details", "about"):
                    tab = page.locator(f'nav a[href="#{section}"]')
                    if mobile:
                        tab.tap()
                    else:
                        tab.click()
                    expect(page.locator(f"#{section}")).to_be_visible()
                    expect(page.locator("main section:visible")).to_have_count(1 if phone else 6)
                    if section == "grades":
                        card = page.locator("#mechanism-list article").first
                        established = page.locator("#grades article").first
                        expect(established.locator(".grade-badge")).to_have_text("A")
                        expect(established.locator(".stage")).to_have_text(
                            "A · Proven for symptoms: these treatments can ease movement symptoms."
                        )
                        for grade in page.locator("#data").evaluate("el => JSON.parse(el.textContent).research"):
                            if grade["stage"]:
                                line = f"{grade['grade']} · {grade['stage']}: {grade['stageReason']}"
                                group = page.locator("#grades article").filter(
                                    has=page.get_by_role("heading", name=grade["name"], exact=True)
                                )
                                expect(group.locator(".grade-badge")).to_have_text(grade["grade"])
                                expect(group.locator(".stage")).to_have_text(line)
                        expect(card).to_contain_text("active trial")
                        expect(card).to_contain_text("Furthest phase")
                        expect(card).to_contain_text("Research momentum")
                        measured = card.get_by_text("How this is measured", exact=True)
                        score = card.get_by_text("Research score:", exact=False)
                        expect(score).to_be_hidden()
                        measured.click()
                        expect(score).to_be_visible()
                        measured.click()
                        expect(page.locator("#symptom-research article")).to_have_count(1)
                        expect(page.locator("#biomarker-research .grade-badge")).to_have_count(0)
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
            page.goto(url + "#research")
            expect(page.locator("nav .active")).to_have_text("Grades")
            expect(page).to_have_url(url + "#grades")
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
