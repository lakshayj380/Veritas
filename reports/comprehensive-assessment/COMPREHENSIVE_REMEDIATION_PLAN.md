# MEDSECURE — COMPREHENSIVE STRATEGIC REMEDIATION PLAN
**Document Reference:** `MEDSHIELD-REMPLAN-COMP-2026`  
**Classification:** RESTRICTED / ENGINEERING BLUEPRINT  
**Date:** November 25, 2026  
**Authors:** Principal Security Architect & Senior DevSecOps Lead  

---

## 1. Executive Summary & Prioritization Matrix

This remediation plan establishes the ongoing engineering blueprint for transitioning MedSecure from a verified local/staging security architecture to a production-grade, highly available healthcare privacy system.

| Priority Tier | Finding / Initiative | Risk Category | Complexity | Implementation Order |
| :--- | :--- | :--- | :--- | :--- |
| **P1 (High)** | `MED-PLAN-01`: Asynchronous Celery + Redis Document Worker Pipeline | Availability / Scalability | High | Order 1 |
| **P1 (High)** | `MED-PLAN-02`: Production HashiCorp Vault KMS Transit Integration | Key Management / Non-Repudiation | Medium | Order 2 |
| **P2 (Medium)** | `MED-PLAN-03`: Continuous Automated Dependency Lockfile Scanning | Supply Chain Security | Low | Order 3 |
| **P2 (Medium)** | `MED-PLAN-04`: Reverse Proxy Rate Limiting & Web Application Firewall | DoS / Network Perimeter | Medium | Order 4 |
| **P3 (Low)** | `MED-PLAN-05`: Automated Database Archival & Crypto-Shredded Purge Automation | Storage Hygiene & Compliance | Low | Order 5 |

---

## 2. Detailed Remediation & Engineering Specifications

### 2.1 Item MED-PLAN-01: Asynchronous Celery + Redis Worker Pipeline
1. **Finding ID:** `MED-PLAN-01`
2. **Title:** Asynchronous Distributed Worker Pipeline for Heavy OCR and Batch Ingestion
3. **Severity:** Medium (Availability Risk)
4. **Confidence:** High
5. **Affected Module:** `backend/medshield/pipeline.py`, `backend/medshield/sandbox.py`, `backend/medshield/services.py`
6. **Exact Files:** `backend/medshield/services.py`, `backend/medshield/sandbox.py`, `backend/medshield/api/routers/documents.py`
7. **Root Cause:** Current document processing executes via synchronous calls or in-process FastAPI `BackgroundTasks`. Heavy multi-page OCR jobs can saturate FastAPI worker threads.
8. **Attack Reproduction:** Concurrent upload of 20 high-resolution scanned documents (50+ pages each) results in threadpool starvation and elevated API response latencies.
9. **Confidentiality Impact:** None.
10. **Integrity Impact:** None.
11. **Availability Impact:** Elevated latency or HTTP 504 gateway timeouts for interactive API users during heavy OCR processing.
12. **Recommended Solution:** Deploy Celery workers with a Redis broker running on an isolated internal network. Offload `services.process()` to Celery tasks with durable retry logic, dead-letter queues, and tenant-scoped task parameters.
13. **Dependencies:** Redis 7+, Celery 5.x.
14. **Required Architectural Changes:** Add `worker` container to `docker-compose.yml`; update `api/routers/documents.py` to enqueue task IDs.
15. **Regression Test:** Load test enqueuing 50 concurrent documents; verify FastAPI API P95 latency remains <50ms.
16. **Acceptance Criteria:** Document processing state transitions asynchronously (`RECEIVED` -> `PROCESSING` -> `REVIEW_PENDING`) without blocking ASGI worker threads.
17. **Priority:** P1 (High)
18. **Engineering Complexity:** High
19. **Implementation Order:** Order 1
20. **Rollback Considerations:** Feature flag fallback to local `BackgroundTasks` if Redis broker is unreachable.

---

### 2.2 Item MED-PLAN-02: Production HashiCorp Vault KMS Transit Integration
1. **Finding ID:** `MED-PLAN-02`
2. **Title:** Mandatory Hardware/KMS Key Custody via Vault Transit
3. **Severity:** Medium (Defense-in-Depth)
4. **Confidence:** High
5. **Affected Module:** `backend/medshield/security/keys.py`
6. **Exact Files:** `backend/medshield/security/keys.py`, `backend/medshield/config.py`
7. **Root Cause:** Staging and development use `LocalKeyProvider` with an environment-derived `MEDSHIELD_MASTER_KEY`.
8. **Attack Reproduction:** Host OS root compromise allows memory dumping of environment variables, exposing the root key encryption key.
9. **Confidentiality Impact:** Critical in the theoretical event of host root compromise.
10. **Integrity Impact:** High.
11. **Availability Impact:** Low.
12. **Recommended Solution:** Enforce `VaultKeyProvider` in production deployments using HashiCorp Vault Transit Engine with AppRole / Kubernetes Service Account authentication and automated DEK unwrap audit logging.
13. **Dependencies:** HashiCorp Vault 1.15+.
14. **Required Architectural Changes:** Provision Vault cluster; configure Transit secrets engine mount `/transit/keys/medshield-<tenant>`.
15. **Regression Test:** `test_keys_vault.py` running against ephemeral Vault Docker container.
16. **Acceptance Criteria:** `LocalKeyProvider` disabled in production mode (`MEDSHIELD_ENV=production`); all unwraps authenticated through Vault token.
17. **Priority:** P1 (High)
18. **Engineering Complexity:** Medium
19. **Implementation Order:** Order 2
20. **Rollback Considerations:** Key export backup in cold KMS store.

---

### 2.3 Item MED-PLAN-03: Continuous Automated Dependency Lockfile Scanning
1. **Finding ID:** `MED-PLAN-03`
2. **Title:** Automated CI/CD Dependency Vulnerability Gating
3. **Severity:** Low (Preventative)
4. **Confidence:** High
5. **Affected Module:** CI/CD Workflow
6. **Exact Files:** `.github/workflows/security.yml`, `frontend/package.json`
7. **Root Cause:** Transitive dependencies in the Node ecosystem frequently publish CVEs after release.
8. **Attack Reproduction:** Introducing a vulnerable transitive package via npm without manual `npm audit` review.
9. **Confidentiality Impact:** Medium.
10. **Integrity Impact:** Medium.
11. **Availability Impact:** Low.
12. **Recommended Solution:** Integrate `npm audit --omit=dev --audit-level=high` and `pip-audit` into GitHub Actions CI pipeline to break the build on any newly discovered high/critical vulnerability.
13. **Dependencies:** GitHub Actions / CI runner.
14. **Required Architectural Changes:** CI pipeline update.
15. **Regression Test:** Push PR with a dummy vulnerable dependency; verify CI build fails automatically.
16. **Acceptance Criteria:** Zero unapproved High/Critical CVEs allowed into main/production branch.
17. **Priority:** P2 (Medium)
18. **Engineering Complexity:** Low
19. **Implementation Order:** Order 3
20. **Rollback Considerations:** None.

---

### 2.4 Item MED-PLAN-04: Reverse Proxy Rate Limiting & WAF
1. **Finding ID:** `MED-PLAN-04`
2. **Title:** Edge Network Reverse Proxy Rate Limiting & Web Application Firewall
3. **Severity:** Low (Perimeter Hardening)
4. **Confidence:** High
5. **Affected Module:** Network Perimeter
6. **Exact Files:** `nginx/nginx.conf` or Cloudflare WAF configuration
7. **Root Cause:** In-process rate limiting in FastAPI consumes application worker CPU cycles during flood attacks.
8. **Attack Reproduction:** Sending 5,000 HTTP requests/sec to `/api/auth/login` causes Python ASGI event loop overhead.
9. **Confidentiality Impact:** None.
10. **Integrity Impact:** None.
11. **Availability Impact:** Moderate application CPU consumption under DDoS.
12. **Recommended Solution:** Configure NGINX `limit_req_zone` or Cloudflare WAF rules at the ingress layer to drop volumetric request bursts before forwarding to Uvicorn.
13. **Dependencies:** NGINX / Cloudflare.
14. **Required Architectural Changes:** Ingress proxy deployment.
15. **Regression Test:** Flood ingress proxy with `wrk` / `ab`; verify backend receives bounded request rates.
16. **Acceptance Criteria:** HTTP 429 Too Many Requests returned at edge without Uvicorn CPU spike.
17. **Priority:** P2 (Medium)
18. **Engineering Complexity:** Medium
19. **Implementation Order:** Order 4
20. **Rollback Considerations:** Adjust rate limit burst thresholds.

---

### 2.5 Item MED-PLAN-05: Automated Database Archival & Shredded Blob Cleanup
1. **Finding ID:** `MED-PLAN-05`
2. **Title:** Scheduled Purge of Crypto-Shredded Blobs & Expired Export Records
3. **Severity:** Low (Storage Optimization)
4. **Confidence:** High
5. **Affected Module:** `backend/medshield/storage/blobs.py`, `backend/medshield/services.py`
6. **Exact Files:** `backend/medshield/storage/blobs.py`, `backend/medshield/services.py`
7. **Root Cause:** When documents are crypto-shredded, their DEK is destroyed, rendering ciphertext inert, but encrypted binary blobs remain on disk until manual deletion.
8. **Attack Reproduction:** Shredding 10,000 documents leaves disk space occupied by unreadable ciphertext.
9. **Confidentiality Impact:** None (Ciphertext is cryptographically shredded).
10. **Integrity Impact:** None.
11. **Availability Impact:** Long-term disk space consumption.
12. **Recommended Solution:** Implement a nightly cleanup cron job that identifies shredded documents and deletes associated physical files from `storage/originals/`, `storage/candidates/`, and `storage/exports/`.
13. **Dependencies:** Python background cron or Celery Beat.
14. **Required Architectural Changes:** Add `purge_shredded()` routine.
15. **Regression Test:** Shred document; run purge routine; verify zero orphaned blob files remain on filesystem.
16. **Acceptance Criteria:** Storage disk space reclaimed automatically within 24 hours of crypto-shredding.
17. **Priority:** P3 (Low)
18. **Engineering Complexity:** Low
19. **Implementation Order:** Order 5
20. **Rollback Considerations:** None.
