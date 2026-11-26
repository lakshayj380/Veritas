"""Synthetic local upload/review/protection test with real offline TrOCR."""
from __future__ import annotations

import argparse
import io
import os
import tempfile
import time
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("model_dir")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="medshield-trocr-upload-") as temp:
        os.environ.update({"MEDSHIELD_TROCR_MODEL_DIR": str(Path(args.model_dir).resolve()),
                           "MEDSHIELD_DATA_DIR": temp, "MEDSHIELD_DATABASE_PROFILE": "local_offline",
                           "MEDSHIELD_DATABASE_URL": "sqlite:///" + (Path(temp) / "test.db").as_posix(),
                           "MEDSHIELD_SEED_DEMO": "0", "MEDSHIELD_SANDBOX": "1", "FIREBASE_PROJECT_ID": ""})
        from fastapi.testclient import TestClient
        from PIL import Image
        from medshield.api.app import create_app
        from medshield import sandbox

        fixture = Path(__file__).resolve().parents[1] / "samples" / "handwritten_form.png"
        try:
            with TestClient(create_app()) as client:
                signup = client.post("/api/auth/signup", json={"organisation": "Synthetic Handwriting Clinic",
                    "name": "Synthetic Reviewer", "email": "synthetic-trocr@example.test", "password": "Safe-test-Password-42"})
                assert signup.status_code == 201, "Synthetic signup failed"
                headers = {"x-csrf-token": signup.json()["csrf"]}
                start = time.perf_counter()
                uploaded = client.post("/api/documents", headers=headers,
                    files={"file": ("fictional.png", fixture.read_bytes(), "image/png")}, data={"policy": "public"})
                assert uploaded.status_code == 202, f"Upload failed: {uploaded.status_code}"
                doc_id = uploaded.json()["id"]
                detail = client.get(f"/api/documents/{doc_id}").json()
                assert detail["state"] == "REVIEW_PENDING", f"Unexpected state: {detail['state']}"
                found = client.get(f"/api/documents/{doc_id}/findings").json()["findings"]
                pending = [f for f in found if f["review"] == "pending"]
                assert any("ocr:coverage-review" in f["sources"] for f in pending)
                extracted = " ".join(f.get("text", "") for f in found)
                name_detected = "priya" in extracted.lower() and "verma" in extracted.lower()
                phone_detected = "9811122334" in "".join(c for c in extracted if c.isdigit())
                print(f"Upload through analysis: {time.perf_counter() - start:.2f} s (TestClient waits for background work); "
                      f"findings: {len(found)}; review pending: {len(pending)}; "
                      f"synthetic name detected: {name_detected}; synthetic phone detected: {phone_detected}", flush=True)
                review = client.post(f"/api/reviews/{doc_id}/decisions", headers=headers,
                    json={"decisions": [{"finding_id": f["id"], "decision": "confirm"} for f in pending],
                          "additions": [], "note": "Synthetic review", "complete": True})
                assert review.status_code == 200, f"Synthetic review failed: {review.status_code}"
                detail = client.get(f"/api/documents/{doc_id}").json()
                assert detail["state"] == "AWAITING_APPROVAL", f"Verification did not pass: {detail['state']}"
                version = detail["current_version"]
                image = client.get(f"/api/documents/{doc_id}/versions/{version}/pages/1.png")
                assert image.status_code == 200
                with Image.open(io.BytesIO(image.content)) as result:
                    assert max(result.convert("RGB").getpixel((20, 20))) < 50
                print(f"Synthetic review, redaction and independent verification: {detail['state']}; "
                      f"version {version}; whole-page review region redacted", flush=True)
        finally:
            sandbox._reset_pool()
            from medshield.storage.db import reset_engine_for_tests
            reset_engine_for_tests()
            if os.name == "nt":
                time.sleep(1)  # allow Windows to release temporary SQLite handles


if __name__ == "__main__":
    main()
