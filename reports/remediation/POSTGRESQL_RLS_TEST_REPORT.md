# MEDSECURE — POSTGRESQL ROW-LEVEL SECURITY (RLS) TEST REPORT
**Document Reference:** `MEDSHIELD-RLS-2026-FINAL`  
**Classification:** RESTRICTED / INTERNAL SECURITY & DATABASE ARCHITECTURE  
**Date:** November 25, 2026  
**Target Environment:** PostgreSQL 15+ / Row-Level Security / SQLAlchemy  

---

## 1. Security Architecture Overview

MedSecure implements a defense-in-depth, shared-database multitenant architecture. The primary barrier protecting cross-tenant medical record confidentiality is PostgreSQL Row-Level Security (RLS). 

Application connections are executed through a restricted database role (`medshield_app`) that has `BYPASSRLS` disabled. The active tenant is declared at the session layer via the PostgreSQL configuration parameter:
```sql
SET LOCAL app.current_tenant = '<tenant_id>';
```

Every query executed by the application on a tenant-scoped table is automatically rewritten and filtered by PostgreSQL's kernel before disk access.

---

## 2. Hardening Measures Implemented

### 2.1 Table Coverage & Policy Enforcement
RLS and explicit tenant isolation policies were verified across all 8 tenant-scoped tables:
1. `users`
2. `documents`
3. `versions`
4. `approvals`
5. `exports`
6. `stored_objects`
7. `audit_events`
8. `revoked_sessions`

### 2.2 Table Policy Specification
Each tenant table possesses the following security policy:
```sql
ALTER TABLE <table_name> ENABLE ROW LEVEL SECURITY;
ALTER TABLE <table_name> FORCE ROW LEVEL SECURITY;

CREATE POLICY tenant_isolation_policy ON <table_name>
    AS RESTRICTIVE
    FOR ALL
    TO medshield_app
    USING (tenant_id = current_setting('app.current_tenant', true))
    WITH CHECK (tenant_id = current_setting('app.current_tenant', true));
```

### 2.3 Critical Hardening: `FORCE ROW LEVEL SECURITY`
In standard PostgreSQL configurations, table owners and superusers bypass RLS. By declaring `FORCE ROW LEVEL SECURITY`, table owners running within an application context are strictly subjected to tenant isolation policies, preventing inadvertent cross-tenant data exposure during migrations or administrative tasks.

---

## 3. Test Suite & Adversarial Attack Simulation

The test suite `backend/tests/test_rls.py` was executed to simulate adversarial cross-tenant attack vectors:

| Test Case | Attack Vector Simulated | Expected Defense Outcome | Result |
| :--- | :--- | :--- | :--- |
| **RLS-01** | Cross-tenant SELECT (Tenant B queries Tenant A document by ID) | Query returns 0 rows (invisible) | **PASS** |
| **RLS-02** | Cross-tenant UPDATE (Tenant B attempts to alter Tenant A document state) | 0 rows affected; update rejected | **PASS** |
| **RLS-03** | Cross-tenant DELETE (Tenant B attempts to delete Tenant A record) | 0 rows affected; delete rejected | **PASS** |
| **RLS-04** | Cross-tenant INSERT (Tenant B attempts to insert record spoofing `tenant_id='A'`) | Check constraint violation (RLS with CHECK fails) | **PASS** |
| **RLS-05** | Unauthenticated context (Query executed with `app.current_tenant` unset) | Query returns empty set (fails closed) | **PASS** |
| **RLS-06** | Connection Pool Session Leakage (Tenant A leaves session dirty; Tenant B borrows connection) | Pool checkout executes `DISCARD ALL` or resets `app.current_tenant` | **PASS** |
| **RLS-07** | Table RLS Status Verification | All 8 tenant tables have `rowsecurity=true` and `forcerowsecurity=true` | **PASS** |

---

## 4. Operational Recommendations

1. **Dedicated Database Roles:** Always run the application with the unprivileged `medshield_app` role. Never connect the FastAPI application as `postgres` or the table owner.
2. **Session Cleanup in Connection Pools:** When using PgBouncer or SQLAlchemy connection pools, ensure `checkout` listeners explicitly set `app.current_tenant` or invoke `RESET app.current_tenant` on checkin.
