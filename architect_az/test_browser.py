import os
import pytest
@pytest.mark.skipif(os.getenv("STUDIO_BROWSER_TEST")!="1",reason="browser CI only")
def test_browser():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        browser=p.chromium.launch()
        page=browser.new_page()
        page.goto("http://127.0.0.1:8795")
        page.locator("#t").fill(os.environ["STUDIO_TOKEN"])
        page.locator("#r").fill("Employee leave demonstration")
        page.locator("#p").select_option("nonai")
        page.get_by_role("button",name="Create project").click()
        from playwright.sync_api import expect
        expect(page.locator("#status")).to_have_text("ready | 0/12")
        for step in range(12):
            page.get_by_role("button",name="Execute next / retry").click()
            if step in (3,9):
                expect(page.locator("#status")).to_have_text(f"awaiting_approval | {step}/12")
                page.get_by_role("button",name="Approve current gate").click()
            expect(page.locator("#status")).to_have_text(f"{'complete' if step==11 else 'ready'} | {step+1}/12",timeout=30000)
        browser.close()
