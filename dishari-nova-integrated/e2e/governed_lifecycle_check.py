"""Disposable browser smoke for PM -> release readiness. Docker result is explicitly stubbed.
Run: python e2e/governed_lifecycle_check.py (requires Playwright and Chromium).
Set DISHARI_E2E_PR=1 to exercise the gated publication UI against an in-memory GitHub fixture.
No model, remote Git or deployment operations are performed.
"""
import json
import os
from pathlib import Path
import socket
import sys
import tempfile
import threading
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from playwright.sync_api import sync_playwright, expect
import uvicorn

with tempfile.TemporaryDirectory(prefix="nova-governed-e2e-") as directory:
    os.environ.update({
        "DISHARI_DEMO_LOGIN": "1", "DISHARI_REVIEW_MODE": "1",
        "DISHARI_GITHUB_AUTO": "0", "DISHARI_MONITORING": "0",
        **{key: str(Path(directory) / filename) for key, filename in {
            "DISHARI_DEMO_AUTH_DB": "auth.db", "DISHARI_APPROVAL_DB": "approval.db",
            "DISHARI_HUMAN_REVIEW_DB": "human.db", "DISHARI_CODEGEN_DIR": "jobs",
            "DISHARI_DB": "factory.db", "DISHARI_COST_DB": "cost.db",
            "DISHARI_EVENTS_DB": "events.db", "DISHARI_ROUTING_DB": "routing.db",
        }.items()},
    })
    from factory.app import app
    from factory import codegen, requirement_review
    test_pr=os.getenv("DISHARI_E2E_PR")=="1"
    if test_pr:
        sys.path.insert(0,str(ROOT/"tests"))
        from governed_git_fixture import FakeGitHub
        from factory import governed_git
        remote=FakeGitHub(repository="example/calculator-demo")
        os.environ.update(DISHARI_GOVERNED_PR="1",DISHARI_GITHUB_OWNER="example",DISHARI_GOVERNED_PR_REPOS=remote.repository)
        governed_git.api=remote.api
        remote.fail_pr_once=True
    # This smoke validates UI/backend stage gates, not actual worker execution.
    codegen.run_container = lambda *args: 0
    draft_id, job_id = "d"*32, "e"*32
    req = codegen.Requirement(requirements="Create a calculator", mode="local",
                              repository="calculator-demo", model="fixture",
                              normalize_rtf=True, approval_id=draft_id)
    spec = {"role":"Developer", "task":"Create calculator", "format":["Python"], "clarifications":[]}
    with requirement_review.db() as db:
        db.execute("INSERT INTO drafts VALUES (?,?,?,?,?)",
                   (draft_id, requirement_review.canonical(req), json.dumps(spec), 1, "approved"))
    with socket.socket() as sock:
        sock.bind(("127.0.0.1",0)); port=sock.getsockname()[1]
    base=f"http://127.0.0.1:{port}"
    server=uvicorn.Server(uvicorn.Config(app,host="127.0.0.1",port=port,log_level="warning"))
    thread=threading.Thread(target=server.run,daemon=True);thread.start()
    try:
        for _ in range(200):
            if server.started: break
            time.sleep(.05)
        assert server.started
        with sync_playwright() as p:
            executable=os.getenv("DISHARI_CHROMIUM_EXECUTABLE")
            browser=p.chromium.launch(**({"executable_path":executable} if executable else {}))
            context=browser.new_context(viewport={"width":1440,"height":900})
            page=context.new_page()
            errors=[]
            page.on("pageerror",lambda e:errors.append(str(e)))
            def login(role):
                context.clear_cookies()
                page.goto(base+"/login")
                page.get_by_label("Username",exact=True).fill(role)
                page.get_by_label("Password",exact=True).fill(role)
                page.get_by_role("button",name="Sign in").click()
                expect(page.locator("#demoIdentity")).to_contain_text(role)
                page.get_by_role("button",name="Human Control Center",exact=True).click()
                h=page.frame_locator("#humanReviewFrame")
                expect(h.locator("#identity")).to_contain_text(role+" · "+role)
                return h
            def approve(h,expected):
                expect(h.locator("#caseState")).to_have_text(expected)
                expect(h.locator("#approveDecision")).to_be_disabled()
                for checkbox in h.locator("#roleChecklist input").all(): checkbox.check()
                expect(h.locator("#approveDecision")).to_be_enabled()
                h.locator("#comment").fill("Reviewed evidence for "+expected+" (disposable fixture)")
                h.locator("#approveDecision").click()
                expect(h.locator("#caseState")).not_to_have_text(expected)
            h=login("admin")
            h.locator("#adminCreate summary").click()
            h.locator("#kind").select_option("requirement")
            h.locator("#workflow").select_option("governed")
            h.locator("#title").fill("Calculator requirement")
            h.locator("#ref").fill(draft_id)
            h.locator("#criteria").fill("Addition works\nDivision handles zero")
            if test_pr: h.locator("#publishPR").check()
            h.locator("#description").fill("Approve exact calculator scope")
            h.locator("#create").click()
            expect(h.locator("#caseTitle")).to_have_text("Calculator requirement")
            h=login("manager")
            h.get_by_role("button",name="Calculator requirement",exact=False).click()
            approve(h,"pending")
            approved,_,governed=requirement_review.consume(req,include_routing=True,include_lifecycle=True)
            assert governed and approved==spec
            root=codegen.ROOT/job_id;root.mkdir(parents=True)
            (root/"calc.py").write_text("def add(a,b): return a+b\n")
            (root/"test_calc.py").write_text("import unittest\n")
            codegen.JOBS[job_id]={"id":job_id,"status":"passed","stage":"passed","mode":"local",
                "repository":"calculator-demo","approval_id":draft_id,"approved_rtf":spec,"governed_lifecycle":True,
                "started_at":time.time(),"events":[],"digest":codegen.source_digest(root),"harness":{"acceptance":{"status":"not_configured"}}}
            h=login("admin")
            h.locator("#adminCreate summary").click()
            h.locator("#kind").select_option("code")
            h.locator("#workflow").select_option("governed")
            h.locator("#title").fill("Calculator release")
            h.locator("#ref").fill(job_id)
            h.locator("#description").fill("Review existing generated code")
            h.locator("#create").click()
            expect(h.locator("#caseTitle")).to_have_text("Calculator release")
            h=login("developer")
            h.get_by_role("button",name="Calculator release",exact=False).click()
            h.locator("#comment").fill("Developer approved saved source")
            h.get_by_role("button",name="Submit saved revision for Docker validation").click()
            if test_pr:
                expect(h.locator("#caseState")).to_have_text("publish failed",timeout=16000)
                expect(h.locator("#prError")).to_contain_text("Fixture PR creation rejected")
                h.locator("#comment").fill("Retry exact draft PR")
                h.get_by_role("button",name="Retry feature branch & draft PR").click()
            expect(h.locator("#caseState")).to_have_text("engineering",timeout=16000)
            if test_pr:
                expect(h.locator("#prLink")).to_have_attribute("href","https://github.com/example/calculator-demo/pull/1")
                expect(h.locator("#prStatus")).to_have_text("published")
                assert len(remote.refs)==2 and len(remote.prs)==1

            for role,stage in [("engineering","engineering"),("qa","qa"),("security_reviewer","security"),("product_owner","product owner"),("release","release")]:
                h=login(role)
                h.get_by_role("button",name="Calculator release",exact=False).click()
                expect(h.locator("#lifecycleHero")).to_be_visible()
                approve(h,stage)
            expect(h.locator("#lifeOwner")).to_contain_text("Release-ready")
            expect(h.locator("#releaseEvidenceLink")).to_be_visible()
            expect(h.locator("#deliveryLink")).to_be_hidden()
            if test_pr:
                expect(h.locator("#prLink")).to_be_visible()
                assert remote.refs["main"]==remote.base and remote.prs[0]["draft"]

            h.get_by_role("button",name="Product owner Complete",exact=True).click()
            expect(h.locator("#stageEvidence")).to_contain_text("Division handles zero")
            if os.getenv("DISHARI_GOVERNED_SCREENSHOT"):
                page.goto(base+"/human-review")
                page.locator("#filter").select_option("done")
                page.get_by_role("button",name="Calculator release",exact=False).click()
                expect(page.locator("#lifeOwner")).to_contain_text("Release-ready")
                page.screenshot(path=os.environ["DISHARI_GOVERNED_SCREENSHOT"],full_page=True)
            # Review page at mobile width must not require horizontal scrolling.
            page.goto(base+"/human-review")
            page.set_viewport_size({"width":390,"height":844})
            page.locator("#filter").select_option("done")
            page.get_by_role("button",name="Calculator release",exact=False).click()
            expect(page.locator("#lifeOwner")).to_contain_text("Release-ready")
            assert page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth+2")
            assert not errors,errors
            browser.close()
    finally:
        server.should_exit=True;thread.join(timeout=10)
print("Governed lifecycle browser smoke passed (Docker worker stubbed"+("; GitHub fixture exercised" if test_pr else "")+").")
