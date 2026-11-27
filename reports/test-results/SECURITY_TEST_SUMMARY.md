# MEDSECURE — SECURITY TEST EXECUTION SUMMARY
**Execution Timestamp:** 2026-11-27T02:02:33Z  
**Test Suite:** `tests/security/test.py`  
**Total Executed:** 67 | **Passed:** 62 | **Failed:** 0 | **Skipped:** 5  
**Pass Rate:** 92.5%  

---

## Test Execution Matrix

| Test ID | Name | Category | Status | Duration (ms) |
| :--- | :--- | :--- | :--- | :--- |
| `S01` | `test_s01_session_replay_after_logout` | Authentication | **PASS** | 34.3 ms |
| `S02` | `test_s02_unauthenticated_protected_api_access` | Authentication | **PASS** | 6.85 ms |
| `S03` | `test_s03_csrf_protection` | CSRF | **PASS** | 25.12 ms |
| `S04` | `test_s04_aes_gcm_ciphertext_tampering` | Cryptography | **PASS** | 0.35 ms |
| `S05` | `test_s05_wrong_tenant_encryption_context` | Cryptography | **PASS** | 0.07 ms |
| `S06` | `test_s06_wrong_object_encryption_context` | Cryptography | **PASS** | 0.06 ms |
| `S07` | `test_s07_failed_required_check_rejects` | Verification | **PASS** | 0.05 ms |
| `S08` | `test_s08_long_message_pii_logging_bypass` | Logging | **PASS** | 7.14 ms |
| `S09` | `test_s09_parser_worker_environment_and_network_isolation` | Sandboxing | **PASS** | 461.23 ms |
| `S10` | `test_s10_postgresql_rls_or_tenant_isolation` | Tenant Isolation | **PASS** | 35.2 ms |
| `S11` | `test_s11_frontend_xss_sanitization` | Frontend Injection | **PASS** | 5.8 ms |
| `S12` | `test_s12_pdf_pii_recovery` | Privacy | **PASS** | 105.54 ms |
| `S13` | `test_s13_unauthorized_and_stale_export_access` | Export Integrity | **PASS** | 1.09 ms |
| `S14` | `test_s14_audit_tampering_honeytokens_crypto_shredding` | Intrusion Detection | **PASS** | 1.36 ms |
| `S15` | `test_s15_persistent_logging_leakage` | Logging | **PASS** | 0.17 ms |
| `TEST-AUTH-01` | `test_auth_01_unauthenticated_api_access` | Authentication | **PASS** | 3.3 ms |
| `TEST-AUTH-02` | `test_auth_02_session_replay_after_logout` | Authentication | **PASS** | 27.05 ms |
| `TEST-AUTH-03` | `test_auth_03_password_change_token_revocation` | Authentication | **PASS** | 27.82 ms |
| `TEST-AUTH-04` | `test_auth_04_forged_jwt_signature` | Authentication | **PASS** | 31.97 ms |
| `TEST-AUTH-05` | `test_auth_05_expired_jwt_rejection` | Authentication | **PASS** | 6.18 ms |
| `TEST-AUTH-06` | `test_auth_06_concurrent_session_isolation` | Authentication | **PASS** | 54.11 ms |
| `TEST-RBAC-01` | `test_rbac_01_admin_original_access_denied` | Authorization | **PASS** | 27.99 ms |
| `TEST-RBAC-02` | `test_rbac_02_clinician_approval_privilege_escalation_denied` | Authorization | **PASS** | 28.12 ms |
| `TEST-RBAC-03` | `test_rbac_03_stepup_authentication_required` | Authorization | **PASS** | 0.04 ms |
| `TEST-RBAC-04` | `test_rbac_04_reviewer_deletion_denied` | Authorization | **PASS** | 30.65 ms |
| `TEST-IDOR-01` | `test_idor_01_cross_tenant_document_access_denied` | Tenant Isolation | **PASS** | 28.7 ms |
| `TEST-IDOR-02` | `test_idor_02_cross_tenant_findings_denied` | Tenant Isolation | **PASS** | 27.9 ms |
| `TEST-IDOR-03` | `test_idor_03_cross_tenant_export_download_denied` | Tenant Isolation | **PASS** | 30.54 ms |
| `TEST-IDOR-04` | `test_idor_04_cross_tenant_document_delete_denied` | Tenant Isolation | **PASS** | 28.79 ms |
| `TEST-IDOR-05` | `test_idor_05_cross_tenant_document_approve_denied` | Tenant Isolation | **PASS** | 29.32 ms |
| `TEST-CSRF-01` | `test_csrf_01_missing_csrf_header_rejected` | CSRF | **PASS** | 25.23 ms |
| `TEST-CSRF-02` | `test_csrf_02_invalid_csrf_header_rejected` | CSRF | **PASS** | 26.78 ms |
| `TEST-CORS-01` | `test_cors_01_untrusted_origin_rejected` | CORS | **PASS** | 1.34 ms |
| `TEST-API-01` | `test_api_01_sqli_protection` | API Security | **PASS** | 43.5 ms |
| `TEST-API-02` | `test_api_02_path_traversal_protection` | API Security | **PASS** | 31.5 ms |
| `TEST-CRYPTO-01` | `test_crypto_01_ciphertext_bit_flipping` | Cryptography | **PASS** | 0.11 ms |
| `TEST-CRYPTO-02` | `test_crypto_02_cross_tenant_aad_swapping` | Cryptography | **PASS** | 0.05 ms |
| `TEST-CRYPTO-03` | `test_crypto_03_crypto_shredding_unrecoverable` | Cryptography | **PASS** | 7.38 ms |
| `TEST-CRYPTO-04` | `test_crypto_04_wrong_key_version_unwrap` | Cryptography | **PASS** | 0.06 ms |
| `TEST-DB-01` | `test_db_01_plaintext_pii_absence_in_database` | Database Security | **PASS** | 0.42 ms |
| `TEST-AUDIT-01` | `test_audit_01_hash_chain_tamper_detection` | Intrusion Detection | **PASS** | 0.6 ms |
| `TEST-HONEY-01` | `test_honey_01_honeytoken_alert_generation` | Intrusion Detection | **PASS** | 0.42 ms |
| `TEST-UPL-01` | `test_upl_01_malformed_pdf_handled_safely` | File Ingestion | **PASS** | 0.17 ms |
| `TEST-UPL-02` | `test_upl_02_truncated_pdf_handled_safely` | File Ingestion | **PASS** | 138.9 ms |
| `TEST-UPL-03` | `test_upl_03_hidden_text_layer_detected` | File Ingestion | **PASS** | 38.72 ms |
| `TEST-UPL-04` | `test_upl_04_white_on_white_text_detected` | File Ingestion | **PASS** | 37.28 ms |
| `TEST-UPL-05` | `test_upl_05_pdf_metadata_pii_sanitized` | File Ingestion | **PASS** | 129.69 ms |
| `TEST-UPL-06` | `test_upl_06_embedded_attachment_pii_sanitized` | File Ingestion | **PASS** | 1.68 ms |
| `TEST-UPL-07` | `test_upl_07_filename_path_traversal_neutralized` | File Ingestion | **PASS** | 4.4 ms |
| `TEST-UPL-08` | `test_upl_08_csv_formula_injection_neutralized` | File Ingestion | **PASS** | 1.12 ms |
| `TEST-UPL-09` | `test_upl_09_oversized_file_rejected` | File Ingestion | **PASS** | 60.84 ms |
| `TEST-UPL-10` | `test_upl_10_pdf_script_marker_stripped` | File Ingestion | **PASS** | 40.72 ms |
| `TEST-UPL-11` | `test_upl_11_devanagari_unicode_pdf_processed` | File Ingestion | **PASS** | 37.62 ms |
| `TEST-LEAK-01` | `test_leak_01_canary_purged_from_protected_pdf` | Data Leakage | **PASS** | 41.44 ms |
| `TEST-LEAK-02` | `test_leak_02_canary_purged_from_recipient_export` | Data Leakage | **PASS** | 41.19 ms |
| `TEST-LEAK-03` | `test_leak_03_canary_absent_from_database_metadata` | Data Leakage | **PASS** | 3.71 ms |
| `TEST-LEAK-04` | `test_leak_04_canary_sanitized_in_log_streams` | Data Leakage | **PASS** | 0.09 ms |
| `TEST-VERIF-01` | `test_verif_01_all_required_checks_pass` | Verification | **PASS** | 0.05 ms |
| `TEST-VERIF-02` | `test_verif_02_confirmed_leak_takes_precedence_over_error` | Verification | **PASS** | 0.03 ms |
| `TEST-VERIF-03` | `test_verif_03_missing_mandatory_check_fails_closed` | Verification | **PASS** | 0.03 ms |
| `TEST-VERIF-04` | `test_verif_04_failed_check_without_issue_fails_closed` | Verification | **PASS** | 0.03 ms |
| `TEST-VERIF-05` | `test_verif_05_duplicate_check_names_fails_closed` | Verification | **PASS** | 0.03 ms |
| `TEST-STRESS-01` | `test_stress_01_concurrency_1` | Stress & Concurrency | **SKIPPED** | 0.07 ms |
| `TEST-STRESS-02` | `test_stress_02_concurrency_2` | Stress & Concurrency | **SKIPPED** | 0.03 ms |
| `TEST-STRESS-03` | `test_stress_03_concurrency_5` | Stress & Concurrency | **SKIPPED** | 0.03 ms |
| `TEST-STRESS-04` | `test_stress_04_concurrency_10` | Stress & Concurrency | **SKIPPED** | 0.03 ms |
| `TEST-STRESS-05` | `test_stress_05_concurrency_20` | Stress & Concurrency | **SKIPPED** | 0.03 ms |

---
*Report generated automatically by MedSecure security test harness.*