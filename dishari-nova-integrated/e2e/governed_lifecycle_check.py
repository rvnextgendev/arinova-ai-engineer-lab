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
                expect(page.locator("#novaRoleHome")).to_be_visible()
                page.get_by_role("button",name="Manage review queue" if role=="admin" else "Open my reviews",exact=True).click()
                h=page.frame_locator("#humanReviewFrame")
                expect(h.locator("#identity")).to_contain_text(role+" · "+role)
                return h
            def approve(h,expected):
                expect(h.locator("#caseState")).to_have_text(expected)
                expect(h.locator("#approveDecision")).to_be_disabled()
                checks=h.locator("#roleChecklist input").all()
                for checkbox in checks: checkbox.check()
                expect(h.locator("#reviewProgress")).to_have_text(f"{len(checks)} of {len(checks)} checks completed")
                expect(h.locator("#approveDecision")).to_be_enabled()
                h.locator("#approveDecision").click()
                expect(h.locator("#decisionFeedback")).to_contain_text("10 or more characters")
                expect(h.locator("#comment")).to_be_focused()
                h.locator("#comment").fill("Reviewed evidence for "+expected+" (disposable fixture)")
                h.locator("#approveDecision").click()
                expect(h.locator("#caseState")).not_to_have_text(expected)
            h=login("admin")
            page.get_by_role("button", name="Requirement Approval & Execution",exact=True).click()
            r=page.frame_locator("#approvalFrame")
            expect(r.locator("#generateDraft")).to_be_enabled()
            r.locator("#generateDraft").click()
            expect(r.locator("#actionFeedback")).to_contain_text("at least 5 characters")
            r.locator("#savedDraft summary").click()
            r.locator("#ident").fill(draft_id)
            r.get_by_role("button",name="Load saved draft").click()
            expect(r.locator("#rtfTask")).to_have_value(spec["task"])
            expect(r.locator("#repo")).to_have_value("calculator-demo")
            expect(r.locator("#start")).to_be_enabled()
            r.locator("#rtfTask").fill("Unsaved change")
            expect(r.locator("#start")).to_be_disabled()
            expect(r.locator("#pmLink")).to_be_hidden()
            r.locator("#rtfTask").fill(spec["task"])
            r.locator("#rtfQuestions").fill("Confirm numeric precision")
            expect(r.locator("#approveDraft")).to_be_disabled()
            expect(r.locator("#pmLink")).to_be_hidden()
            r.locator("#rtfQuestions").fill("")
            expect(r.locator("#start")).to_be_enabled()
            expect(r.locator("#pmLink")).to_be_visible()
            if os.getenv("DISHARI_UX_SCREENSHOTS"):
                print("Desktop layout",page.evaluate("""() => ({viewport:innerWidth, aside:document.querySelector('#novaSidebar').getBoundingClientRect().toJSON(), main:document.querySelector('#factoryWorkspace').getBoundingClientRect().toJSON(), sidebarVar:getComputedStyle(document.documentElement).getPropertyValue('--nova-sidebar'), position:getComputedStyle(document.querySelector('#novaSidebar')).position})"""),flush=True)
                page.screenshot(path=os.getenv("DISHARI_UX_SCREENSHOTS")+"/requirement.png")
                frame=page.locator("#approvalFrame").content_frame
                frame.locator("#reviewSection").screenshot(path=os.getenv("DISHARI_UX_SCREENSHOTS")+"/requirement-form.png")
            with page.expect_popup() as popup_info:
                r.locator("#pmLink").click()
            intake=popup_info.value
            intake.on("pageerror",lambda e:errors.append(str(e)))
            expect(intake.locator("#adminCreate")).to_have_attribute("open","")
            expect(intake.locator("#kind")).to_have_value("requirement")
            expect(intake.locator("#workflow")).to_have_value("governed")
            expect(intake.locator("#ref")).to_have_value(draft_id)
            assert not intake.request.get(base+"/api/human-review").json()["cases"]
            intake.locator("#create").click()
            expect(intake.locator("#createFeedback")).to_contain_text("acceptance scenario")
            intake.locator("#title").fill("Calculator requirement")
            intake.locator("#criteria").fill("Addition works\nDivision handles zero")
            if test_pr: intake.locator("#publishPR").check()
            intake.locator("#description").fill("Approve exact calculator scope")
            intake.locator("#create").click()
            expect(intake.locator("#caseTitle")).to_have_text("Calculator requirement")
            intake.close()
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
            page.get_by_role("button",name="Requirement Approval & Execution",exact=True).click()
            r=page.frame_locator("#approvalFrame")
            r.locator("#monitorJob").fill(job_id)
            r.locator("#watchJob").click()
            expect(r.locator("#jobNextTitle")).to_have_text("Ready for governed developer review")
            expect(r.locator("#jobReviewLink")).to_be_visible()
            with page.expect_popup() as popup_info:
                r.locator("#jobReviewLink").click()
            enroll=popup_info.value
            enroll.on("pageerror",lambda e:errors.append(str(e)))
            expect(enroll.locator("#kind")).to_have_value("code")
            expect(enroll.locator("#workflow")).to_have_value("governed")
            expect(enroll.locator("#ref")).to_have_value(job_id)
            enroll.locator("#title").fill("Calculator release")
            enroll.locator("#description").fill("Review existing generated code")
            enroll.locator("#create").click()
            expect(enroll.locator("#caseTitle")).to_have_text("Calculator release")
            enroll.close()
            h=login("developer")
            h.locator("#queueSearch").fill("missing-title")
            expect(h.locator("#queue")).to_contain_text("No matching reviews")
            h.locator("#queueSearch").fill("calculator")
            expect(h.get_by_role("button",name="Calculator release",exact=False)).to_be_visible()
            h.locator("#nextTask").click()
            expect(h.locator("#caseTitle")).to_have_text("Calculator release")
            expect(h.locator("#nextActionTitle")).to_have_text("Review the generated code")
            h.locator("#nextActionButton").click()
            expect(h.locator("#source")).to_be_visible()
            h.locator("#fileSearch").fill("test_calc.py")
            expect(h.locator("#fileCount")).to_contain_text("1 of 2")
            expect(h.locator("#filelist")).to_contain_text("test_calc.py")
            h.locator("#fileSearch").fill("")
            h.locator("#filelist").get_by_role("button",name="calc.py",exact=True).click()
            h.locator("#source").fill("def add(a,b): return a+b+1")
            h.locator("#backToDecision").click()
            h.get_by_role("button",name="Submit saved revision for Docker validation").click()
            expect(h.locator("#decisionFeedback")).to_contain_text("Save or discard")
            h.get_by_role("button",name="Source editor",exact=True).click()
            h.locator("#discard").click()
            expect(h.locator("#source")).to_have_value("def add(a,b): return a+b\n")
            h.locator("#backToDecision").click()
            if os.getenv("DISHARI_UX_SCREENSHOTS"):
                page.screenshot(path=os.getenv("DISHARI_UX_SCREENSHOTS")+"/developer.png")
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
