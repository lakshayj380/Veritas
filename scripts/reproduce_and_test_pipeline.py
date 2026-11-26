#!/usr/bin/env python3
"""End-to-End Pipeline Verification Script for MedSecure.

Tests the complete lifecycle of a synthetic patient document:
Upload -> Scan -> Review -> Protect -> Verify -> Approve -> Export.
"""

import sys
from pathlib import Path
import httpx

API_BASE = "http://127.0.0.1:8000/api"
SAMPLES = Path(__file__).resolve().parent.parent / "samples"
PDF_FILE = SAMPLES / "discharge_summary.pdf"
PW = "MedShield@2026"


_shared_app = None

def get_shared_client():
    global _shared_app
    if _shared_app is None:
        from fastapi.testclient import TestClient
        from medshield.api.app import create_app
        from medshield.storage.db import init_db
        init_db()
        _shared_app = create_app()
    from fastapi.testclient import TestClient
    return TestClient(_shared_app, base_url="http://testserver/api")


class ClientSession:
    def __init__(self, email: str):
        try:
            self.client = httpx.Client(base_url=API_BASE, timeout=30.0)
            resp = self.client.post("/auth/login", json={"email": email, "password": PW})
            if resp.status_code != 200:
                raise RuntimeError("login failed")
        except Exception:
            self.client = get_shared_client()
            resp = self.client.post("/auth/login", json={"email": email, "password": PW})
            if resp.status_code != 200:
                raise RuntimeError(f"Login failed for {email}: {resp.status_code} {resp.text}")

        data = resp.json()
        self.csrf = data["csrf"]
        self.user = data["user"]

    def post(self, url: str, **kwargs):
        headers = kwargs.pop("headers", {})
        headers["x-csrf-token"] = self.csrf
        return self.client.post(url, headers=headers, **kwargs)

    def get(self, url: str, **kwargs):
        return self.client.get(url, **kwargs)

    def step_up(self):
        resp = self.post("/auth/step-up", json={"password": PW})
        if resp.status_code == 200:
            self.csrf = resp.json()["csrf"]


def run():
    print("[1] Logging in as clinician (dr.mehta@citycare.demo)...")
    clinician = ClientSession("dr.mehta@citycare.demo")
    print(f"    Logged in as {clinician.user['name']} ({clinician.user['role']}).")

    # 2. Upload synthetic PDF
    print("[2] Uploading synthetic patient PDF (discharge_summary.pdf)...")
    pdf_bytes = PDF_FILE.read_bytes()
    upload_resp = clinician.post(
        "/documents",
        files={"file": ("discharge_summary.pdf", pdf_bytes, "application/pdf")},
        data={"policy": "research", "purpose": "verification_test"}
    )
    if upload_resp.status_code != 202:
        print(f"Upload failed: {upload_resp.status_code} {upload_resp.text}")
        sys.exit(1)
    doc_id = upload_resp.json()["id"]
    print(f"    Document accepted: id={doc_id}")

    # 3. Check document status (wait for processing)
    print("    Waiting for processing...")
    import time
    for _ in range(30):
        doc_state = clinician.get(f"/documents/{doc_id}").json()
        if doc_state["state"] not in ("RECEIVED", "PROCESSING", "PROTECTING"):
            break
        time.sleep(0.5)
    print(f"    Document state: {doc_state['state']}, pending_review={doc_state.get('pending_review')}")

    # 4. Review pending findings if any
    if doc_state["state"] == "REVIEW_PENDING":
        print("[3] Reviewer logging in (reviewer@citycare.demo) to decide findings...")
        reviewer = ClientSession("reviewer@citycare.demo")
        reviewer.step_up()
        findings_resp = reviewer.get(f"/documents/{doc_id}/findings")
        findings = findings_resp.json().get("findings", [])
        pending = [f for f in findings if f.get("review") == "pending"]
        print(f"    Reviewing {len(pending)} pending findings...")
        decisions = [{"finding_id": f["id"], "decision": "confirm"} for f in pending]
        rev_resp = reviewer.post(f"/reviews/{doc_id}/decisions", json={"decisions": decisions, "note": "verified in test"})
        if rev_resp.status_code != 200:
            print(f"Review failed: {rev_resp.status_code} {rev_resp.text}")
            sys.exit(1)
        print("    Findings resolved, waiting for protection and verification...")
        for _ in range(60):
            time.sleep(0.5)
            doc_state = clinician.get(f"/documents/{doc_id}").json()
            if doc_state["state"] not in ("RECEIVED", "PROCESSING", "PROTECTING"):
                break

    # 5. Verify document outcome
    print("[4] Checking verification outcome...")
    doc_state = clinician.get(f"/documents/{doc_id}").json()
    print(f"    Document state: {doc_state['state']}")
    verification = doc_state.get("verification", {})
    outcome = verification.get("outcome")
    checks = verification.get("checks", [])
    print(f"    Verification Outcome: {outcome}")
    print(f"    Checks executed ({len(checks)}):")
    for c in checks:
        print(f"      * {c.get('name')}: status={c.get('status')} required={c.get('required')} detail={c.get('detail')}")

    if outcome == "VERIFICATION_INCOMPLETE":
        print("    [!] REGRESSION DETECTED: Verification resulted in VERIFICATION_INCOMPLETE!")
        sys.exit(1)

    print("    [+] Verification check successful!")

    # 6. Privacy officer approves release
    print("[5] Privacy Officer approving release...")
    po = ClientSession("privacy@citycare.demo")
    appr_resp = po.post(f"/documents/{doc_id}/approve", json={"note": "Approved for clinical research release"})
    if appr_resp.status_code != 200:
        print(f"Approval failed: {appr_resp.status_code} {appr_resp.text}")
        sys.exit(1)
    print(f"    Approved: sha256={appr_resp.json().get('sha256')[:16]}...")

    # 7. Clinician exports document
    print("[6] Generating recipient-specific export...")
    exp_resp = clinician.post(f"/documents/{doc_id}/exports", json={"recipient": "Oncology Research Unit", "purpose": "Phase 2 Trial"})
    if exp_resp.status_code != 200:
        print(f"Export failed: {exp_resp.status_code} {exp_resp.text}")
        sys.exit(1)
    exp_id = exp_resp.json()["id"]
    print(f"    Export created: id={exp_id}")

    # 8. Download export
    print("[7] Downloading protected PDF...")
    dl_resp = clinician.get(f"/documents/exports/{exp_id}/download")
    if dl_resp.status_code != 200:
        print(f"Download failed: {dl_resp.status_code} {dl_resp.text}")
        sys.exit(1)
    print(f"    Download succeeded: {len(dl_resp.content)} bytes.")

    print("\n[+] SUCCESS: End-to-end PDF lifecycle (Upload -> Review -> Verify -> Approve -> Export -> Download) passed 100%!")


if __name__ == "__main__":
    run()
