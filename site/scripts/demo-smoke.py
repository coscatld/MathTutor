"""Optional Playwright smoke checks for the exported, bilingual GitHub Pages site.

Requires Python Playwright and a local Chrome. No production site or API is used.
"""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from playwright.sync_api import Browser, expect, sync_playwright

EXPORT = Path(__file__).resolve().parents[1] / "out"


class PagesHandler(SimpleHTTPRequestHandler):
    def translate_path(self, path):
        return super().translate_path(path.removeprefix("/MathTutor"))

    def copyfile(self, source, outputfile):
        try:
            super().copyfile(source, outputfile)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            # Switching pages cancels in-flight Next.js link prefetches.
            pass

    def log_message(self, *_):
        pass


def exercise(browser: Browser, base: str, lang: str, width: int):
    zh = lang == "zh"
    page = browser.new_page(viewport={"width": width, "height": 900}, locale=lang)
    page.set_default_timeout(8000)
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.on("response", lambda r: errors.append((r.status, r.url)) if r.status >= 400 else None)

    def fit():
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), (page.url, width)

    def switch(topic):
        tab = page.locator(f'a[href="#{topic}"]').first
        tab.click()
        expect(tab).to_have_attribute("aria-current", "location")

    def button(text):
        page.get_by_role("button", name=text, exact=True).click()

    def slider(text):
        return page.get_by_role("slider", name=text, exact=True)

    # Separate the release links, interactive plots and published data from the lab.
    page.emulate_media(reduced_motion="reduce")
    page.goto(f"{base}/{lang}/")
    expect(page.locator(".launch-release")).to_have_attribute(
        "href", "https://github.com/coscatld/MathTutor/releases/tag/v1.1.0"
    )
    wave = page.locator(".wave-canvas")
    expect(page.locator(".wave-controls button")).to_have_attribute(
        "aria-label", "播放波形" if zh else "Play waves"
    )
    page.wait_for_function("document.querySelector('.wave-canvas').width !== 300")
    wave_before = wave.screenshot()
    page.locator(".wave-controls input").press("End")
    expect(page.locator(".wave-value")).to_contain_text("3.0")
    assert wave.screenshot() != wave_before
    page.locator(".step-math input").fill("4")
    page.locator(".step-sheet button[type=submit]").click()
    expect(page.locator("#step-feedback")).to_have_attribute("data-valid", "true")
    page.locator(".step-top button").click()
    expect(page.locator(".step-math input")).to_have_value("10")
    page.locator('a[href="#benchmark"]').click()
    active = page.locator(".bench-row[aria-pressed=true]")
    expect(active).to_contain_text("45.83%")
    page.locator(".bench-row").nth(2).click()
    expect(page.locator(".bench-note")).to_contain_text("12 / 24 → 2 / 24")
    fit()
    button("证据登记" if zh else "Records")
    expect(page.locator(".bench-note")).to_contain_text("4 / 24 → 11 / 24")
    button("主动诊断" if zh else "Diagnosis")
    expect(active).to_contain_text("1.25%")
    expect(page.locator(".bench-note")).to_contain_text("18 / 1,440")
    fit()
    page.locator(".launch-hero .launch-button").click()
    for ext in ("exe","dmg"):
        expect(page.locator(f'a[href*="/download/v1.1.0/"][href$=".{ext}"]')).to_be_visible()
    expect(page.locator("article details")).to_have_count(2)
    for details in page.locator("article details").all():
        details.locator("summary").click()
        checksum = details.locator("code")
        expect(checksum).to_be_visible()
        assert len(checksum.inner_text().strip()) == 64
    fit()
    page.goto(f"{base}/{lang}/demo/#solid")
    # Matching the fragment requires the exported client to have hydrated.
    expect(page.locator('a[href="#solid"]').first).to_have_attribute("aria-current", "location")
    switch("calculus")
    result = page.locator(".mt-lab-result:visible")
    graph = page.locator('.mt-lab-plot:visible svg[role="img"]')
    bounds = graph.bounding_box()
    graph.click(position={"x": bounds["width"] * 0.65, "y": bounds["height"] * 0.5})
    tangent = slider("切点 x" if zh else "Tangent at x")
    assert tangent.input_value() != "0"
    expect(result).to_contain_text("极大值" if zh else "local maximum")
    fit()
    a = slider("参数 a" if zh else "Parameter a")
    a.press("Home")
    expect(result).to_contain_text("没有驻点" if zh else "no stationary")
    for _ in range(8):
        a.press("ArrowRight")
    expect(result).to_contain_text("原点是驻点" if zh else "origin is stationary")
    fit()

    switch("solid")
    if width >= 1000:
        graph.locator('line[stroke="transparent"]').click()
        expect(result).not_to_contain_text("sin θ")
        graph.locator("polygon").first.click()
    else:
        button("直线 AC₁" if zh else "Line AC₁")
        expect(result).not_to_contain_text("sin θ")
        button("底面 ABCD" if zh else "Base ABCD")
    expect(result).to_contain_text("1/√3")
    fit()
    view = slider("旋转视角" if zh else "View angle")
    initial = view.input_value()
    graph.scroll_into_view_if_needed()
    box = graph.bounding_box()
    x, y = box["x"] + box["width"] * .4, box["y"] + box["height"] * .5
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x + 72, y, steps=10)
    page.mouse.up()
    expect(view).not_to_have_value(initial)
    expect(result).to_contain_text("1/√3")
    slider("高度 CC₁" if zh else "Height CC₁").press("ArrowRight")
    expect(result).to_contain_text("3/√17")
    fit()

    switch("equation")
    draft = page.get_by_role("textbox").first
    draft.fill("2x=10\nx=2")
    button("核验步骤" if zh else "Check steps")
    expect(page.get_by_text("末行单独" if zh else "final value satisfies")).to_be_visible()
    draft.fill("2x=4\nx=2")
    button("核验步骤" if zh else "Check steps")
    expect(page.get_by_text("订正后的步骤" if zh else "revised steps pass")).to_be_visible()
    fit()
    switch("calculus")
    expect(a).to_have_value("0")
    switch("equation")
    expect(draft).to_have_value("2x=4\nx=2")

    page.goto(f"{base}/{lang}/features/")
    fit()
    page.locator('a[href*="/demo/#solid"]').first.click()
    expect(result).to_contain_text("AC₁")
    page.goto(f"{base}/{lang}/docs/developer/testing-evaluation/")
    expect(page.locator(f'article a[href="/MathTutor/{lang}/demo/"]').first).to_be_visible()
    fit()
    assert not errors, errors
    page.close()
    print(f"{lang} {width}px passed", flush=True)


if __name__ == "__main__":
    if not (EXPORT / ".nojekyll").is_file():
        raise SystemExit("Run npm --prefix site run build first")
    handler = partial(PagesHandler, directory=str(EXPORT))
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server, sync_playwright() as pw:
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            browser = pw.chromium.launch(channel="chrome", headless=True)
            print("Chrome", browser.version)
            for lang in ["zh", "en"]:
                for width in [1366, 375, 320]:
                    exercise(browser, f"http://127.0.0.1:{server.server_port}/MathTutor", lang, width)
            browser.close()
        finally:
            server.shutdown()
