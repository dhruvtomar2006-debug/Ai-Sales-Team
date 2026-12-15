"""Phase 2 Step 4 Playwright E2E verification against real FastAPI + Next.js servers."""

import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request

from playwright.sync_api import expect, sync_playwright


REPO_ROOT = Path(__file__).resolve().parents[3]
API_DIR = REPO_ROOT / "apps" / "api"
WEB_DIR = REPO_ROOT / "apps" / "web"
ARTIFACT_DIR = Path(
    os.environ.get(
        "E2E_SCREENSHOT_DIR",
        str(Path.home() / ".gemini" / "antigravity" / "brain" / "64e54c4f-3d4e-454b-9853-90e7d6073d62" / "scratch"),
    )
)


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _wait_http(url: str, proc: subprocess.Popen[str], name: str, timeout_sec: float = 60.0) -> None:
    deadline = time.monotonic() + timeout_sec
    last_err = None
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            raise RuntimeError(f"{name} exited early with code {proc.returncode}")
        try:
            with urllib.request.urlopen(url, timeout=3.0) as resp:
                if resp.status < 500:
                    return
        except Exception as exc:
            last_err = exc
            time.sleep(0.5)
    raise RuntimeError(f"Server at {url} did not become ready within {timeout_sec}s: {last_err}")


def run_e2e() -> None:
    ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
    api_port = _find_free_port()
    web_port = _find_free_port()
    api_url = f"http://127.0.0.1:{api_port}"
    web_url = f"http://127.0.0.1:{web_port}"

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_path = Path(tmpdir)
        db_file = tmp_path / "phase2_e2e.db"

        api_env = os.environ.copy()
        api_env.update(
            {
                "APP_ENV": "test",
                "AUTH_PROVIDER": "local_jwt",
                "DATABASE_URL": f"sqlite:///{db_file.as_posix()}",
                "JWT_SECRET_KEY": "e2e-local-test-secret-key-at-least-32-chars",
                "CREDENTIALS_ENCRYPTION_KEY": "e2e-local-test-cred-key-at-least-32-chars",
                "CORS_ORIGINS": web_url,
            }
        )
        web_env = os.environ.copy()
        web_env.update(
            {
                "NEXT_PUBLIC_AUTH_PROVIDER": "local_jwt",
                "NEXT_PUBLIC_API_URL": api_url,
                "PORT": str(web_port),
            }
        )

        api_log_path = tmp_path / "api.log"
        web_log_path = tmp_path / "web.log"
        api_log_f = api_log_path.open("w", encoding="utf-8")
        web_log_f = web_log_path.open("w", encoding="utf-8")

        api_proc = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(api_port)],
            cwd=str(API_DIR),
            env=api_env,
            stdout=api_log_f,
            stderr=subprocess.STDOUT,
            text=True,
        )
        next_bin = WEB_DIR / "node_modules" / "next" / "dist" / "bin" / "next"
        web_proc = subprocess.Popen(
            ["node", str(next_bin), "dev", "-p", str(web_port), "-H", "127.0.0.1"],
            cwd=str(WEB_DIR),
            env=web_env,
            stdout=web_log_f,
            stderr=subprocess.STDOUT,
            text=True,
        )

        try:
            _wait_http(f"{api_url}/api/v1/health", api_proc, "uvicorn", timeout_sec=45.0)
            _wait_http(f"{web_url}/auth", web_proc, "next-dev", timeout_sec=60.0)

            bad_csv = tmp_path / "bad_formula.csv"
            bad_csv.write_text("company_name,email\n=CMD(1),bad@acme.io\n", encoding="utf-8")

            good_csv = tmp_path / "prospects.csv"
            good_csv.write_text(
                "company_name,domain,industry,country,employee_count_evidence,description,full_name,title,email\n"
                "ApexFlow,APEXFLOW.IO,AI Automation SaaS,IN,50 employees,Needs AI sales workflow automation,Meera Nair,Founder,Meera@ApexFlow.io\n"
                "apexflow,https://www.apexflow.io/contact,AI Automation SaaS,IN,,,Meera Nair,Founder,meera@apexflow.io\n"
                "QuietByte,quietbyte.in,SaaS,IN,,,Kabir Sen,CTO,kabir@quietbyte.in\n",
                encoding="utf-8",
            )

            with sync_playwright() as p:
                browser = p.chromium.launch(headless=True)

                # --- CONTEXT 1: Tenant A Owner Full E2E Flow ---
                ctx_a = browser.new_context(viewport={"width": 1440, "height": 900})
                page = ctx_a.new_page()

                # 1. Register Workspace Tenant A
                page.goto(f"{web_url}/auth", wait_until="networkidle")
                page.get_by_role("button", name="New Company Setup").click()
                inputs = page.locator("form input")
                inputs.nth(0).fill("E2E Alpha Corp")
                inputs.nth(1).fill("Alpha Owner")
                inputs.nth(2).fill("alpha_owner@example.com")
                inputs.nth(3).fill("StrongPassword123!")
                page.get_by_role("button", name="Create Company Workspace").click()
                page.wait_for_url(f"{web_url}/", timeout=30000)

                # Verify zero JWT tokens leaked in browser localStorage
                ls_len = page.evaluate("() => window.localStorage.length")
                assert ls_len == 0, f"Expected empty localStorage, found {ls_len} keys"

                # 2. Onboard & upload Company Brain doc so drafts cite real Brain content
                page.goto(f"{web_url}/onboarding", wait_until="networkidle")
                onb_inputs = page.locator("form input")
                onb_inputs.nth(0).fill("Alpha Revenue AI")
                onb_inputs.nth(3).fill("AI Sales Workflow Automation")
                page.get_by_role("button", name="Save Company Onboarding").click()
                expect(page.get_by_text("Saved company profile for")).to_be_visible(timeout=15000)

                page.goto(f"{web_url}/company-brain", wait_until="networkidle")
                brain_file = tmp_path / "brain.txt"
                brain_file.write_text("Alpha Revenue AI automates SaaS B2B outreach with human approval gates.", encoding="utf-8")
                page.locator("form input").nth(0).fill("Alpha Overview")
                page.locator("input[type='file']").set_input_files(str(brain_file))
                page.get_by_role("button", name="Upload & Index Document").click()
                expect(page.get_by_text("Alpha Overview", exact=True)).to_be_visible(timeout=15000)

                # 3. Leads & CSV Import: test invalid CSV failure + recovery with valid CSV
                page.goto(f"{web_url}/leads", wait_until="networkidle")
                page.locator("#csv-upload-input").set_input_files(str(bad_csv))
                page.get_by_role("button", name="Import CSV Leads").click()
                expect(page.get_by_text("dangerous spreadsheet formula")).to_be_visible(timeout=15000)

                page.locator("#csv-upload-input").set_input_files(str(good_csv))
                page.get_by_role("button", name="Import CSV Leads").click()
                expect(page.get_by_text("Created 2 lead(s), Deduplicated 1 duplicate row(s)")).to_be_visible(timeout=15000)
                expect(page.get_by_text("ApexFlow").first).to_be_visible()
                expect(page.get_by_text("QuietByte").first).to_be_visible()

                # Qualify ApexFlow & inspect timeline & generate draft
                apex_row = page.locator("div.rounded-lg.p-4").filter(has_text="ApexFlow").first
                quiet_row = page.locator("div.rounded-lg.p-4").filter(has_text="QuietByte").first
                apex_row.get_by_role("button", name="Qualify").click()
                expect(page.get_by_text("Qualification Complete:")).to_be_visible(timeout=15000)
                apex_row.get_by_role("button", name="Timeline").click()
                expect(page.get_by_text("Lead Timeline & CRM Record")).to_be_visible(timeout=15000)
                page.screenshot(path=str(ARTIFACT_DIR / "phase2_leads.png"))

                apex_row.get_by_role("button", name="Generate MOCK Draft").click()
                expect(page.get_by_text("Draft v1 created and queued for human approval")).to_be_visible(timeout=15000)

                # Generate draft for QuietByte too (for unsubscribe test later)
                quiet_row.get_by_role("button", name="Generate MOCK Draft").click()
                expect(page.get_by_text("Draft v1 created and queued for human approval")).to_be_visible(timeout=15000)

                # 4. Approvals: approve ApexFlow v1 first, then edit on /emails to verify fresh approval requirement
                page.goto(f"{web_url}/approvals", wait_until="networkidle")
                expect(page.get_by_text("Pending Approval Queue (2)")).to_be_visible(timeout=15000)
                apex_app = (
                    page.locator("div.rounded-lg")
                    .filter(has_text="ApexFlow")
                    .filter(has=page.get_by_role("button", name="Approve Only"))
                    .first
                )
                apex_app.get_by_role("button", name="Inspect Draft").click()
                expect(page.get_by_text("Draft Inspection:")).to_be_visible(timeout=15000)
                apex_app.get_by_role("button", name="Approve Only").click()
                expect(page.get_by_text("updated to 'approved'")).to_be_visible(timeout=15000)

                # 5. Emails: edit approved ApexFlow draft -> invalidates prior approval -> blocks send -> reapprove+send
                page.goto(f"{web_url}/emails", wait_until="networkidle")
                expect(page.get_by_text("MOCK MODE")).to_be_visible()
                page.locator("button:has-text('ApexFlow')").first.click()
                expect(page.locator("#edit-subject-input")).to_be_visible(timeout=15000)
                page.locator("#edit-subject-input").fill("[MOCK] Edited Subject for ApexFlow")
                page.locator("#edit-body-textarea").fill(
                    "Hi Meera, updated message grounded in Alpha Revenue AI workflows. Reply Unsubscribe to opt out."
                )
                page.get_by_role("button", name="Save Edit (Invalidates Prior Approval)").click()
                expect(page.get_by_text("Draft updated to v2.")).to_be_visible(timeout=15000)
                expect(page.get_by_text("Approval Required Before Mock Send")).to_be_visible()

                # Attempt send before fresh approval -> 403 block shown
                page.get_by_role("button", name="Execute MOCK Send").click()
                expect(page.get_by_text("Action Blocked / Validation Error")).to_be_visible(timeout=15000)

                # Approve & Send BOTH pending approvals cleanly from Approval Center
                page.goto(f"{web_url}/approvals", wait_until="networkidle")
                expect(page.get_by_text("Superseded by newer edit")).to_be_visible(timeout=15000)
                page.get_by_role("button", name="Approve & Send MOCK").first.click()
                expect(page.get_by_text("and [MOCK] email sent")).to_be_visible(timeout=15000)
                expect(page.get_by_text("Pending Approval Queue (1)")).to_be_visible(timeout=15000)
                page.get_by_role("button", name="Approve & Send MOCK").first.click()
                expect(page.get_by_text("and [MOCK] email sent")).to_be_visible(timeout=15000)
                expect(page.get_by_text("Pending Approval Queue (0)")).to_be_visible(timeout=15000)

                # Verify idempotent replay button on /emails
                page.goto(f"{web_url}/emails", wait_until="networkidle")
                page.locator("button:has-text('ApexFlow')").first.click()
                page.get_by_role("button", name="Replay Same Send Request (Test Idempotency)").click()
                expect(page.get_by_text("[MOCK IDEMPOTENT REPLAY]")).to_be_visible(timeout=15000)

                # 6. Outreach Inbox: simulate positive reply on ApexFlow + Unsubscribe on QuietByte
                page.goto(f"{web_url}/inbox", wait_until="networkidle")
                page.locator("button:has-text('ApexFlow')").first.click()
                page.locator("#simulate-reply-input").fill("Yes, let's schedule a meeting Tuesday at 10am!")
                page.get_by_role("button", name="Submit Simulated Reply").click()
                expect(page.get_by_text("Reply Classified: Meeting requested")).to_be_visible(timeout=15000)

                page.locator("button:has-text('QuietByte')").first.click()
                page.locator("#simulate-reply-input").fill("Please unsubscribe me immediately.")
                page.get_by_role("button", name="Submit Simulated Reply").click()
                expect(page.get_by_text("Reply Classified: Unsubscribe")).to_be_visible(timeout=15000)
                expect(page.get_by_text("kabir@quietbyte.in").first).to_be_visible()

                # 7. Meetings: book MOCK meeting for ApexFlow + verify double-booking 409 conflict
                page.goto(f"{web_url}/meetings", wait_until="networkidle")
                apex_opt_val = page.locator("#meeting-lead-select option", has_text="ApexFlow").first.get_attribute("value")
                assert apex_opt_val, "ApexFlow lead option missing in Meetings dropdown"
                page.locator("#meeting-lead-select").select_option(apex_opt_val)
                page.get_by_role("button", name="Book MOCK Meeting").click()
                expect(page.get_by_text("[MOCK] Meeting Confirmed")).to_be_visible(timeout=15000)

                # Double-booking overlap fails with 409
                page.locator("#meeting-start-input").fill("2026-12-28T10:15:00Z")
                page.locator("#meeting-end-input").fill("2026-12-28T10:45:00Z")
                page.get_by_role("button", name="Book MOCK Meeting").click()
                expect(page.get_by_text("HTTP 409")).to_be_visible(timeout=15000)

                # 8. Deals: inspect MOCK deal + lead timeline
                page.goto(f"{web_url}/deals", wait_until="networkidle")
                expect(page.locator("span", has_text="Meeting Booked").first).to_be_visible(timeout=15000)
                page.get_by_role("button", name="Inspect Timeline").first.click()
                expect(page.get_by_text("Lead Timeline & CRM Record")).to_be_visible(timeout=15000)

                # 9. Analytics & Reports: generate daily report + verify separated real vs mock cards
                page.goto(f"{web_url}/analytics", wait_until="networkidle")
                page.get_by_role("button", name="Generate Daily Report").click()
                expect(page.get_by_text("Actual Business Metrics (Real Only)")).to_be_visible(timeout=15000)
                expect(page.get_by_text("MOCK_SIMULATION_ONLY", exact=True)).to_be_visible()
                expect(page.get_by_text("Unavailable Real Telemetry")).to_be_visible()
                page.screenshot(path=str(ARTIFACT_DIR / "phase2_analytics.png"))

                # 10. Mobile responsiveness & drawer navigation check (390x844)
                page.set_viewport_size({"width": 390, "height": 844})
                page.goto(f"{web_url}/leads", wait_until="networkidle")
                overflow = page.evaluate("() => document.documentElement.scrollWidth <= window.innerWidth + 2")
                assert overflow, "Mobile layout on /leads overflowed horizontally"
                page.get_by_role("button", name="Open navigation").click()
                expect(page.get_by_role("link", name="Analytics & Reports").last).to_be_visible()
                page.screenshot(path=str(ARTIFACT_DIR / "phase2_mobile_nav.png"))

                # Provision a viewer user via Tenant A owner API cookie and test Viewer RBAC in UI
                viewer_res = page.evaluate(
                    """async (targetApiUrl) => {
                        const r = await fetch(`${targetApiUrl}/api/v1/auth/members`, {
                            method: 'POST',
                            credentials: 'include',
                            headers: {'Content-Type': 'application/json', 'X-Requested-With': 'XMLHttpRequest'},
                            body: JSON.stringify({
                                email: 'viewer_e2e@example.com',
                                password: 'StrongPassword123!',
                                full_name: 'Viewer E2E',
                                role: 'viewer'
                            })
                        });
                        return r.status;
                    }""",
                    api_url,
                )
                assert viewer_res == 201, f"Failed creating viewer: {viewer_res}"

                page.get_by_role("button", name="Close navigation").click()
                ctx_a.close()

                # --- CONTEXT 2: Tenant A Viewer RBAC Verification ---
                ctx_viewer = browser.new_context(viewport={"width": 1280, "height": 800})
                vpage = ctx_viewer.new_page()
                vpage.goto(f"{web_url}/auth", wait_until="networkidle")
                v_inputs = vpage.locator("form input")
                v_inputs.nth(0).fill("viewer_e2e@example.com")
                v_inputs.nth(1).fill("StrongPassword123!")
                vpage.get_by_role("button", name="Sign In", exact=True).click()
                vpage.wait_for_url(f"{web_url}/", timeout=20000)

                for route in ("/leads", "/emails", "/approvals", "/inbox", "/meetings", "/analytics"):
                    vpage.goto(f"{web_url}{route}", wait_until="networkidle")
                    expect(
                        vpage.get_by_text("read-only", exact=False).or_(vpage.get_by_text("can inspect approvals only")).first
                    ).to_be_visible(timeout=15000)
                ctx_viewer.close()

                # --- CONTEXT 3: Tenant B Cross-Tenant Isolation in UI ---
                ctx_b = browser.new_context(viewport={"width": 1280, "height": 800})
                bpage = ctx_b.new_page()
                bpage.goto(f"{web_url}/auth", wait_until="networkidle")
                bpage.get_by_role("button", name="New Company Setup").click()
                b_inputs = bpage.locator("form input")
                b_inputs.nth(0).fill("E2E Beta Corp")
                b_inputs.nth(1).fill("Beta Owner")
                b_inputs.nth(2).fill("beta_owner@example.com")
                b_inputs.nth(3).fill("StrongPassword123!")
                bpage.get_by_role("button", name="Create Company Workspace").click()
                bpage.wait_for_url(f"{web_url}/", timeout=20000)

                bpage.goto(f"{web_url}/leads", wait_until="networkidle")
                expect(bpage.get_by_text("No leads imported yet")).to_be_visible(timeout=15000)
                assert bpage.get_by_text("ApexFlow").count() == 0

                bpage.goto(f"{web_url}/emails", wait_until="networkidle")
                expect(bpage.get_by_text("No email drafts yet")).to_be_visible(timeout=15000)

                bpage.goto(f"{web_url}/deals", wait_until="networkidle")
                expect(bpage.get_by_text("No pipeline deals yet")).to_be_visible(timeout=15000)

                bpage.goto(f"{web_url}/analytics", wait_until="networkidle")
                expect(bpage.get_by_text("No daily reports generated yet")).to_be_visible(timeout=15000)

                # Phase 3-10 module pages render cleanly with tenant isolation
                for route, expected_text in (
                    ("/campaigns", "Campaign Management"),
                    ("/daily-planner", "Daily Sales Planner"),
                    ("/calls", "Calls & Recordings"),
                    ("/tasks", "Tasks & Activities"),
                    ("/revenue", "Revenue Intelligence"),
                    ("/messaging", "WhatsApp & SMS"),
                ):
                    bpage.goto(f"{web_url}{route}", wait_until="networkidle")
                    expect(bpage.get_by_text(expected_text, exact=False).first).to_be_visible(timeout=15000)

                ctx_b.close()
                browser.close()
                print("PLAYWRIGHT_E2E_ALL_CHECKS_PASSED")
        finally:
            api_proc.terminate()
            web_proc.terminate()
            try:
                api_proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                api_proc.kill()
            try:
                web_proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                web_proc.kill()
            api_log_f.close()
            web_log_f.close()


if __name__ == "__main__":
    run_e2e()
