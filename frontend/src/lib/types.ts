export type Role = "clinician" | "reviewer" | "privacy_officer" | "admin" | "auditor";

export interface Me {
  id: string;
  name: string;
  email: string;
  role: Role;
  tenant: string;
  tenant_name: string;
  stepped_up: boolean;
  stepup_until: number;
  auth_provider: "firebase" | "local";
}

export interface Finding {
  id: string;
  entity_type: string;
  category: string;
  start: number;
  end: number;
  segment: string;
  score: number;
  sources: string[];
  reasons: string[];
  route: "auto" | "review" | "suggest";
  review: "pending" | "confirmed" | "rejected" | "not_required";
  bbox: number[][];
  text?: string;
  label?: string | null;
  manual?: boolean;
  key?: string;
  context?: [string, string] | null;
}

export interface Check {
  name: string;
  required: boolean;
  status: "passed" | "failed" | "error" | "skipped";
  detail: string;
  issues: number;
}

export interface Issue {
  check: string;
  severity: "leak" | "review";
  entity_type: string;
  segment: string;
  start?: number;
  end?: number;
  page?: number;
  detail?: string;
}

export interface Verification {
  outcome: "PASSED_REQUIRED_CHECKS" | "LEAK_DETECTED" | "HITL_REQUIRED" | "VERIFICATION_INCOMPLETE";
  coverage: number;
  checks: Check[];
  issues: Issue[];
}

export interface DocRow {
  id: string;
  name: string;
  kind: string;
  policy: string;
  purpose: string;
  state: string;
  state_reason: string;
  size: number;
  created_at: string;
  updated_at: string;
  owner: string;
  reviewer: string;
  findings: number;
  by_route: Record<string, number>;
  pending_review: number;
  current_version: number;
}

export interface DocDetail extends DocRow {
  summary: {
    by_type?: Record<string, number>;
    by_route?: Record<string, number>;
    total?: number;
    profile?: ColumnProfile[] | null;
    meta?: { pages?: number; ocr_pages?: number[]; page_sizes?: number[][]; codes?: unknown[] } & Record<string, unknown>;
  };
  versions: { number: number; role: string; parent: number | null; sha256: string; outcome: string | null;
    actions: Record<string, unknown>[]; created_at: string; created_by: string }[];
  verification: Verification | null;
  approvals: { version: number; sha256: string; approver: string; note: string; created_at: string }[];
  exports: { id: string; recipient: string; purpose: string; version: number; fingerprinted: boolean;
    created_at: string; expires_at: string; downloads: number }[];
  timeline: { seq: number; ts: string; action: string; actor: string; outcome: string; details: Record<string, unknown> }[];
  can: { view_content: boolean; review: boolean; approve: boolean; export: boolean; view_original: boolean; shred: boolean };
  needs_stepup: boolean;
}

export interface Workspace {
  id: string;
  name: string;
  dual_control: boolean;
  stepup_required: boolean;
  members: number;
  documents: number;
  sample_documents: number;
  samples_loading: boolean;
  samples_error: boolean;
}

export interface ColumnProfile {
  column: string;
  index: number;
  inferred: string | null;
  basis: string;
  votes: Record<string, number>;
  sampled: number;
  agreement: number;
}

export interface Policy {
  key: string;
  title: string;
  purpose: string;
  fingerprint: boolean;
  actions: Record<string, string>;
}
