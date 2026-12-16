from playwright.sync_api import sync_playwright, expect
from uuid import uuid4

with sync_playwright() as p:
    browser=p.chromium.launch()
    page=browser.new_page()
    page.goto("http://127.0.0.1:8795")
    # Default launchers now authenticate; also retain the legacy disabled-mode test.
    if page.url.endswith("/login"):
        page.get_by_label("Username", exact=True).fill("admin")
        page.get_by_label("Password", exact=True).fill("admin")
        page.get_by_role("button", name="Sign in").click()
    expect(page.locator("#connection")).to_have_text("API connected")
    page.get_by_role("button",name="Providers",exact=True).click()
    page.get_by_role("button",name="Refresh health").click()
    expect(page.locator("#health")).to_contain_text('"employee": "ready"')
    page.get_by_role("button",name="Detect technologies").click()
    expect(page.locator("#technology")).to_contain_text("net10.0")
    page.get_by_role("button",name="AI Assistant",exact=True).click()
    page.locator("#file").set_input_files({"name":f"regression-{uuid4()}.txt","mimeType":"text/plain","buffer":b"Regression vacation allowance is 37 days."})
    page.get_by_role("button",name="Index document").click()
    expect(page.locator("#status")).to_contain_text('"chunks": 1')
    page.locator("#provider").select_option("extractive")
    page.locator("#question").fill("Regression vacation allowance")
    page.get_by_role("button",name="Ask",exact=True).click()
    expect(page.locator("#answer")).to_contain_text("37 days")
    page.goto("http://localhost:5080")
    name="Regression "+str(uuid4())
    page.locator("#n").fill(name)
    page.get_by_role("button",name="Add employee").click()
    expect(page.locator("#list")).to_contain_text(name)
    browser.close()
print("Browser checks passed")
