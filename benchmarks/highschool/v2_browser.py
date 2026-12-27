"""Real screenshot OCR and WebSocket smoke. Use a disposable local development profile."""
import argparse
import re
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright


def check(page, url):
    page.goto(url, wait_until="domcontentloaded", timeout=90000)
    intro = page.get_by_text("暂时跳过，使用模板教学", exact=True)
    msg = page.get_by_label("聊天输入", exact=True)
    intro.or_(msg).first.wait_for(timeout=50000)
    if intro.is_visible():
        intro.click()
    msg.wait_for(timeout=35000)
    expect(page.get_by_text("已连接", exact=True).first).to_be_visible()
    # The composer is remounted when the new session is selected.
    current = page.url
    with page.expect_websocket():
        page.get_by_text("新建对话", exact=True).first.click()
    page.wait_for_url(lambda url: url != current and "session=" in url)
    expect(page.get_by_text("已连接", exact=True).first).to_be_visible()
    msg.fill("先写公式 √() + ()")
    msg.press('Home')
    msg.press('Tab')
    assert msg.evaluate("e => e.selectionStart") == len("先写公式 √(")
    msg.fill("测试输入法")
    msg.dispatch_event('compositionstart',{'data':'测'})
    msg.dispatch_event("keydown",{"key":"Enter","isComposing":True,"keyCode":229})
    msg.dispatch_event('compositionend',{'data':'测'})
    expect(msg).to_have_value("测试输入法")
    msg.fill('')
    q=page.context.new_page()
    q.set_content('<div style="width:440px;background:white;padding:36px;font:56px serif;text-align:center">y = x + 2</div>')
    png=q.locator("div").screenshot()
    q.close()
    page.locator("input[type=file][accept*=png]").last.set_input_files({"name":"line.png","mimeType":"image/png","buffer":png})
    page.get_by_text('裁剪与转写',exact=True).click()
    draft=page.get_by_label('可编辑转写')
    draft.fill("已知错项，求导数")
    draft.evaluate('(e)=>{e.focus();e.setSelectionRange(2,4)}')
    page.get_by_text('本机识别',exact=True).click()
    expect(draft).to_have_value(re.compile('^已知.*2，求导数$'))
    print('Vision, retry:',draft.input_value(),flush=True)
    ck=page.get_by_role('checkbox',name=re.compile('已核对符号'))
    ck.check()
    apply=page.get_by_text("仅插入文字",exact=True)
    expect(apply).to_be_enabled()
    page.get_by_text("旋转",exact=True).click()
    expect(apply).to_be_disabled()
    ck.check()
    page.get_by_text("整图",exact=True).click()
    expect(ck).not_to_be_checked()
    draft.fill("曲线 y=x² 在点 (1,1) 处的切线方程，给出完整解答")
    ck.check()
    apply.click()
    expect(msg).to_have_value(re.compile('^曲线'))
    msg.press("Enter")
    expect(page.locator('body')).to_contain_text('切线方程 y=2x-1')
    print('solution OK',flush=True)
    slider = page.get_by_role("slider", name="横坐标 x")
    slider.fill("1")
    expect(slider).to_have_value("1")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("url", help="Address of a disposable development workbench")
    parser.add_argument("--channel", default="chrome")
    args = parser.parse_args()
    uri = urlsplit(args.url)
    if uri.scheme != "http" or uri.hostname not in ("127.0.0.1", "localhost"):
        parser.error("Only use a disposable loopback server")
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel=args.channel, headless=True)
        try:
            expect.set_options(timeout=45000)
            with browser.new_context(viewport={"width":1400, "height":950}, locale="zh-CN") as context:
                check(context.new_page(), args.url)
        finally:
            browser.close()
