"""Real browser login, role menu authorization, observability and logout.
Run against a disposable local instance with DISHARI_DEMO_LOGIN=1,
DISHARI_REVIEW_MODE=1 and isolated SQLite databases.
"""
import os
from playwright.sync_api import sync_playwright, expect

base = os.getenv("DISHARI_E2E_URL", "http://127.0.0.1:8796")
roles = {
    "manager": ("Requirement Approval & Execution", {"quality", "cost"}),
    "management": ("Management", {"quality", "cost"}),
    "developer": ("Code Generation", {"quality", "performance"}),
    "qa": ("Quality & Delivery", {"quality", "validation"}),
    "devops": ("DevOps & Release Management", {"quality", "performance", "health"}),
    "release": ("DevOps & Release Management", {"quality", "validation", "health"}),
}
with sync_playwright() as p:
    path = os.getenv("DISHARI_CHROMIUM_EXECUTABLE")
    browser = p.chromium.launch(**({"executable_path": path} if path else {}))
    page = browser.new_page(viewport={"width":1440,"height":1000})
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(base)
    expect(page).to_have_url(base+"/login")
    # Hold a real invalid-credentials request so the pending state is observable
    # regardless of provider speed. Continue it to the actual auth endpoint.
    login_url = base+"/api/demo-auth/login"
    pending = []
    def hold_login(route):
        pending.append(route)
    page.route(login_url, hold_login)
    page.get_by_label("Username", exact=True).fill("manager")
    page.get_by_label("Password", exact=True).fill("wrong-password")
    button = page.locator("#signIn")
    with page.expect_request(login_url):
        button.click()
    expect(button).to_be_disabled()
    expect(button).to_have_attribute("data-state", "loading")
    expect(button.locator(".spinner")).to_be_visible()
    expect(page.locator("#signInLabel")).to_have_text("Signing in…")
    expect(page.locator("#f")).to_have_attribute("aria-busy", "true")
    # requestSubmit simulates a second submit event, independent of disabled-button protection.
    page.locator("#f").evaluate("(form) => form.requestSubmit()")
    for _ in range(40):
        if pending:
            break
        page.wait_for_timeout(50)
    assert len(pending) == 1
    pending[0].continue_()
    expect(page.locator("#msg")).to_contain_text("Incorrect username or password")
    expect(button).to_be_enabled()
    expect(button.locator(".spinner")).to_be_hidden()
    expect(page.locator("#f")).to_have_attribute("aria-busy", "false")
    expect(page).to_have_url(base+"/login")
    assert page.request.get(base+"/api/demo-auth/me").status == 401
    assert len(pending) == 1
    page.unroute(login_url, hold_login)
    # Simulate a disconnected request without changing backend authentication.
    def disconnect(route):
        route.abort()
    page.route(login_url, disconnect)
    page.get_by_label("Password", exact=True).fill("manager")
    button.click()
    expect(page.locator("#msg")).to_contain_text("Factory service unavailable")
    expect(button).to_be_enabled()
    page.unroute(login_url, disconnect)
    for role in (*roles, "admin"):
        page.get_by_label("Username", exact=True).fill(role)
        page.get_by_label("Password", exact=True).fill(role)
        if role == "manager":
            # Observe the transient success state even when navigation is quick.
            page.evaluate("""() => {
                sessionStorage.removeItem('test-login-success');
                const button = document.querySelector('#signIn');
                new MutationObserver(() => {
                    if (button.dataset.state === 'success' &&
                        document.querySelector('#signInLabel').textContent === 'Signed in') {
                        sessionStorage.setItem('test-login-success', 'yes');
                    }
                }).observe(button, {attributes: true, attributeFilter: ['data-state']});
            }""")
            page.get_by_label("Password", exact=True).press("Enter")
        else:
            page.get_by_role("button", name="Sign in").click()
        expect(page.locator("#demoIdentity")).to_contain_text(role+" · "+role)
        if role == "manager":
            assert page.evaluate("sessionStorage.getItem('test-login-success')") == "yes"
        expect(page.locator("#nav")).to_be_visible()
        me = page.request.get(base+"/api/demo-auth/me").json()
        def visible_studios():
            return set(page.locator("#nav [data-page-link]:visible").evaluate_all("(items) => items.map(b => b.dataset.pageLink)"))
        # All navigation presentations retain exactly the same authorized studios.
        expected = set(me["menus"]) if role != "admin" else None
        for name in ("All Studios","Mission Control","My Workspace"):
            page.get_by_role("button",name=name,exact=True).click()
            visible = visible_studios()
            if expected is not None:
                assert visible == expected, (role,name,visible,expected)
            else:
                assert len(visible)==21, (name,visible)
        page.get_by_role("button",name="Mission Control",exact=True).click()
        visible = visible_studios()
        search = page.get_by_label("Search authorized studios",exact=True)
        search.fill("observability")
        assert visible_studios()=={"Observability & Cost Intelligence"}
        search.press("Escape")
        page.get_by_role("button",name="Collapse sidebar",exact=True).click()
        expect(page.locator("html")).to_have_attribute("data-nova-compact","true")
        page.keyboard.press("Control+k")
        expect(page.locator("html")).to_have_attribute("data-nova-compact","false")
        expect(search).to_be_focused()
        page.get_by_role("button",name="Pin Observability & Cost Intelligence",exact=True).click()
        expect(page.get_by_role("button",name="Unpin Observability & Cost Intelligence",exact=True)).to_be_visible()
        page.get_by_role("button",name="My Workspace",exact=True).click()
        expect(page.get_by_role("button",name="Unpin Observability & Cost Intelligence",exact=True)).to_be_visible()
        page.get_by_role("button",name="All Studios",exact=True).click()
        visible=visible_studios()
        if role != "admin":
            menu, scopes = roles[role]
            assert visible == set(me["menus"])
            page.get_by_role("button",name=menu,exact=True).click()
            expect(page.locator("#heading")).to_have_text(menu)
            assert page.request.get(base+"/api/cost-intelligence/summary").status == 403
            assert page.request.get(base+"/api/mission-control/summary?role=admin").status == 403
            assert page.request.get(base+"/api/model-routing/policy").status == 403
            assert page.request.post(base+"/api/cost-intelligence/budget",
                data={"monthly_usd": 10}, headers={"Origin":base,"X-Nova-Observability":"1"}).status == 403
            page.get_by_role("button",name="Observability & Cost Intelligence",exact=True).click()
            frame = page.frame_locator("#observabilityFrame")
            expect(frame.locator("#roleScope")).to_contain_text(role+" · Read-only")
            for scope in ("quality","cost","performance","validation","health"):
                tab = frame.locator('[data-tab="'+scope+'"]')
                if scope in scopes:
                    expect(tab).to_be_visible()
                    tab.click()
                    expect(frame.locator('[data-panel="'+scope+'"]')).to_be_visible()
                    if scope == "health":
                        expect(frame.locator("#healthRows")).to_contain_text("docker_daemon",timeout=30000)
                else:
                    expect(tab).to_be_hidden()
            expect(frame.locator("#inputRate")).to_have_count(0)
        else:
            assert {"Code Generation","Requirement Approval & Execution","DevOps & Release Management"} <= visible
            expect(page.locator("#connection")).to_have_text("API connected")
            page.get_by_role("button",name="Model Routing Policies",exact=True).click()
            routing=page.frame_locator("#routingFrame")
            expect(routing.locator("#version")).to_contain_text("Version 0")
            expect(routing.locator("#rules .rule")).to_have_count(5)
            expect(routing.locator("#enabled")).not_to_be_checked()
            routing.locator("#enabled").check()
            page.once("dialog",lambda dialog: dialog.accept())
            routing.locator("#save").click()
            expect(routing.locator("#version")).to_have_text("Version 1 · active")
            assert page.request.get(base+"/api/model-routing/policy").json()["policy"]["enabled"] is True
            routing.locator("#history").select_option("0")
            routing.locator("#restore").click()
            expect(routing.locator("#enabled")).not_to_be_checked()
            page.once("dialog",lambda dialog: dialog.accept())
            routing.locator("#save").click()
            expect(routing.locator("#version")).to_have_text("Version 2 · disabled")
            page.get_by_role("button",name="Providers",exact=True).click()
            expect(page.locator("#heading")).to_have_text("Providers")
            page.get_by_role("button",name="Observability & Cost Intelligence",exact=True).click()
            frame = page.frame_locator("#observabilityFrame")
            expect(frame.locator("#overviewTiles")).to_contain_text("Usage records")
            frame.get_by_role("button",name="Token cost & budgets").click()
            expect(frame.locator("#inputRate")).to_be_visible()
            page.get_by_role("button",name="Requirement Approval & Execution",exact=True).click()
            expect(page.frame_locator("#approvalFrame").locator("#jobUsage")).to_have_text("Select a job to inspect its usage ledger.")
            page.get_by_role("button",name="Mission Control",exact=True).click()
            expect(page.locator("#novaActivityState")).to_contain_text("Local counts")
            if os.getenv("DISHARI_E2E_MISSION_FIXTURE")=="1":
                expect(page.locator("#novaActivityStats .nova-stat").filter(has_text="Pending approvals").locator("strong")).to_have_text("1")
                page.get_by_role("button",name="Load job history",exact=True).click()
                expect(page.locator("#missionJobTitle")).to_have_text("CI navigation fixture")
                expect(page.locator("#missionJobStatus")).to_contain_text("Archived")
                expect(page.locator("#missionJobId")).to_have_text("a"*32)
                expect(page.locator("#missionSteps")).to_contain_text("passed")
                page.get_by_role("button",name="Open evidence",exact=True).click()
                expect(page.frame_locator("#approvalFrame").locator("#monitorJob")).to_have_value("a"*32)
            page.reload()
            expect(page.get_by_role("button",name="Mission Control",exact=True)).to_have_attribute("aria-pressed","true")
            expect(page.get_by_role("button",name="Unpin Observability & Cost Intelligence",exact=True)).to_be_visible()
        # Shared education view must not replace the active dashboard or
        # extend a role's authorization to live job/cost APIs.
        page.get_by_role("button",name="Observability & Cost Intelligence",exact=True).click()
        frame = page.frame_locator("#observabilityFrame")
        tab = "cost" if role == "admin" else "quality"
        frame.locator('[data-tab="'+tab+'"]').click()
        link = frame.get_by_role("link", name="Telemetry Architecture", exact=False)
        with page.expect_popup() as popup_info:
            link.click()
        guide = popup_info.value
        guide.on("pageerror", lambda error: errors.append(str(error)))
        expect(guide.get_by_role("heading",name="Telemetry Architecture",exact=True)).to_be_visible()
        expect(guide.locator(".notice")).to_contain_text("illustrative data")
        expect(frame.locator('[data-panel="'+tab+'"]')).to_be_visible()
        if role == "admin":
            for node,title in (("exporter","Application telemetry & exporter"),("alloy","Grafana Alloy"),
                               ("pushgateway","Pushgateway"),("loki","Loki"),("tempo","Tempo"),
                               ("prometheus","Prometheus"),("grafana","Grafana")):
                guide.locator('[data-node="'+node+'"]').click()
                expect(guide.locator("#detailTitle")).to_have_text(title)
            guide.get_by_role("button",name="Metrics",exact=True).click()
            expect(guide.locator('[data-node="alloy"]')).to_have_class("node dim")
            guide.get_by_role("button",name="All signals",exact=True).click()
            guide.locator("#scenario").select_option("failure")
            expect(guide.locator("#traceExample")).to_contain_text("Tests not run")
            for _ in range(5):
                guide.get_by_role("button",name="Next step",exact=True).click()
            expect(guide.locator("#replayStatus")).to_contain_text("Grafana queries")
            expect(guide.locator("#next")).to_be_disabled()
            guide.get_by_role("button",name="Reset",exact=True).click()
            expect(guide.locator("#next")).to_be_enabled()
            guide.get_by_role("button",name="Play example",exact=True).click()
            expect(guide.locator("#play")).to_have_text("Pause")
            guide.locator("#play").click()
            expect(guide.locator("#play")).to_have_text("Play example")
            guide.locator("#theme").click()
        else:
            assert guide.request.get(base+"/api/cost-intelligence/summary").status == 403
        guide.close()
        page.get_by_role("button",name="Sign out").click()
        expect(page).to_have_url(base+"/login")
        assert page.request.get(base+"/api/demo-auth/me").status == 401
    assert not errors, errors
    browser.close()
print("All seven demo account browser login, menus, role scopes and logout checks passed")
