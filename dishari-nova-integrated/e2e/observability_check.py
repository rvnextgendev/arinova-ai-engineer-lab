"""Run with a disposable localhost review instance and empty cost/events DBs.
Uses real API calls; does not invoke Ollama, create GitHub repos or deploy anything.
"""
import os
from playwright.sync_api import sync_playwright, expect

base = os.getenv("DISHARI_E2E_URL", "http://127.0.0.1:8795")
browser_path = os.getenv("DISHARI_CHROMIUM_EXECUTABLE")
with sync_playwright() as p:
    browser = p.chromium.launch(**({"executable_path":browser_path} if browser_path else {}))
    page = browser.new_page(viewport={"width":1440,"height":1000})
    errors=[]
    page.on("pageerror",lambda error:errors.append(str(error)))
    page.goto(base)
    expect(page.locator("#connection")).to_have_text("API connected")
    page.get_by_role("button",name="Observability & Cost Intelligence",exact=True).click()
    frame=page.frame_locator("#observabilityFrame")
    expect(frame.locator("#overviewTiles")).to_contain_text("Usage records")
    expect(frame.locator("#overviewTiles")).to_contain_text("Not recorded")
    frame.get_by_role("button",name="Token cost & budgets").click()
    # Only mutate an explicitly disposable test instance.
    if os.getenv("DISHARI_E2E_DISPOSABLE")=="1":
        frame.locator("#inputRate").fill("0")
        frame.locator("#outputRate").fill("0")
        frame.get_by_role("button",name="Save future rate").click()
        expect(frame.locator("#priceRows")).to_contain_text("llama3.2:3b")
        frame.locator("#monthly").fill("10")
        frame.get_by_role("button",name="Save budget").click()
        frame.get_by_role("button",name="Overview",exact=True).click()
        expect(frame.locator("#budgetSummary")).to_contain_text("$10.00")
    frame.get_by_role("button",name="Model & engine performance").click()
    expect(frame.locator("#modelRows")).to_contain_text("No recorded data")
    frame.get_by_role("button",name="Usage & job history").click()
    expect(frame.locator("#jobResult")).to_contain_text("Select an existing job ID")
    frame.get_by_role("button",name="Infrastructure & integrations").click()
    expect(frame.locator("#healthRows")).to_contain_text("docker_daemon",timeout=30000)
    page.get_by_role("button",name="Requirement Approval & Execution",exact=True).click()
    expect(page.frame_locator("#approvalFrame").locator("#jobUsage")).to_have_text("Select a job to inspect its usage ledger.")
    page.get_by_role("button",name="Code Generation",exact=True).click()
    expect(page.locator("#heading")).to_have_text("Code Generation")
    assert not errors, errors
    browser.close()
print("Observability UI smoke checks passed")
