// One restrained palette: each category has a tint (highlight), a ring and a solid dot.

export const CATEGORY_STYLE: Record<string, { label: string; mark: string; dot: string; text: string }> = {
  name: { label: "Names", mark: "bg-sky-400/[0.16] ring-sky-400/40 text-sky-50", dot: "bg-sky-400", text: "text-sky-300" },
  clinician: { label: "Clinicians", mark: "bg-cyan-400/[0.12] ring-cyan-400/35 text-cyan-50", dot: "bg-cyan-400", text: "text-cyan-300" },
  government_id: { label: "Government IDs", mark: "bg-violet-400/[0.18] ring-violet-400/45 text-violet-50", dot: "bg-violet-400", text: "text-violet-300" },
  health_id: { label: "Health IDs", mark: "bg-teal-400/[0.15] ring-teal-400/40 text-teal-50", dot: "bg-teal-400", text: "text-teal-300" },
  contact: { label: "Contact", mark: "bg-amber-400/[0.15] ring-amber-400/40 text-amber-50", dot: "bg-amber-400", text: "text-amber-300" },
  location: { label: "Location", mark: "bg-emerald-400/[0.14] ring-emerald-400/40 text-emerald-50", dot: "bg-emerald-400", text: "text-emerald-300" },
  date: { label: "Dates", mark: "bg-slate-300/[0.12] ring-slate-300/30 text-slate-50", dot: "bg-slate-300", text: "text-slate-300" },
  financial: { label: "Financial", mark: "bg-pink-400/[0.15] ring-pink-400/40 text-pink-50", dot: "bg-pink-400", text: "text-pink-300" },
  quasi: { label: "Quasi-identifiers", mark: "bg-stone-300/[0.12] ring-stone-300/30 text-stone-50", dot: "bg-stone-400", text: "text-stone-300" },
  visual: { label: "Visual", mark: "bg-orange-400/[0.15] ring-orange-400/40 text-orange-50", dot: "bg-orange-400", text: "text-orange-300" },
  manual: { label: "Reviewer added", mark: "bg-fuchsia-400/[0.18] ring-fuchsia-400/45 text-fuchsia-50", dot: "bg-fuchsia-400", text: "text-fuchsia-300" },
  other: { label: "Other", mark: "bg-white/[0.08] ring-white/20", dot: "bg-subtle", text: "text-fg2" },
};

export const BOX_COLOR: Record<string, string> = {
  name: "#38BDF8", clinician: "#22D3EE", government_id: "#A78BFA", health_id: "#2DD4BF", contact: "#FBBF24",
  location: "#34D399", date: "#94A3B8", financial: "#F472B6", quasi: "#A8A29E", visual: "#FB923C", manual: "#E879F9",
  other: "#94A3B8",
};

export const ENTITY_CATEGORY: Record<string, string> = {
  PATIENT_NAME: "name", RELATIVE_NAME: "name", PERSON: "name", CLINICIAN_NAME: "clinician", CLINICIAN_ID: "clinician",
  AADHAAR: "government_id", AADHAAR_MASKED: "government_id", AADHAAR_VID: "government_id", PAN: "government_id",
  VOTER_ID: "government_id", DRIVING_LICENCE: "government_id", PASSPORT: "government_id", VEHICLE_REG: "government_id",
  ABHA_NUMBER: "health_id", ABHA_ADDRESS: "health_id", MEDICAL_RECORD_NUMBER: "health_id", INSURANCE_ID: "health_id",
  PHONE: "contact", EMAIL: "contact", URL: "contact", IP_ADDRESS: "contact", ADDRESS: "location", PIN_CODE: "location",
  DATE: "date", DATE_OF_BIRTH: "date", AGE: "quasi", BED_WARD: "quasi", BANK_ACCOUNT: "financial", IFSC: "financial",
  UPI_ID: "financial", QR_CODE: "visual", FACE: "visual", HANDWRITTEN_FIELD: "visual",
};

export const ADDABLE_TYPES = [
  "PATIENT_NAME", "RELATIVE_NAME", "PERSON", "CLINICIAN_NAME", "PHONE", "ADDRESS", "AADHAAR", "ABHA_NUMBER",
  "MEDICAL_RECORD_NUMBER", "DATE_OF_BIRTH", "DATE", "EMAIL", "HANDWRITTEN_FIELD", "QR_CODE", "FACE",
];

export function categoryOf(entityType: string, category?: string) {
  return category && CATEGORY_STYLE[category] ? category : ENTITY_CATEGORY[entityType] ?? "other";
}

export function prettyType(t: string) {
  return t
    .toLowerCase()
    .split("_")
    .map((w) => (["id", "pan", "abha", "ip", "url", "upi", "ifsc", "qr", "pin"].includes(w) ? w.toUpperCase() : w))
    .join(" ")
    .replace(/^./, (c) => c.toUpperCase());
}

export const STATE_META: Record<string, { label: string; tone: string; step: number }> = {
  RECEIVED: { label: "Received", tone: "slate", step: 0 },
  PROCESSING: { label: "Scanning", tone: "brand", step: 1 },
  REVIEW_PENDING: { label: "Needs your review", tone: "amber", step: 2 },
  PROTECTING: { label: "Protecting", tone: "brand", step: 3 },
  HITL_PENDING: { label: "Needs attention", tone: "amber", step: 4 },
  AWAITING_APPROVAL: { label: "Ready to approve", tone: "violet", step: 5 },
  APPROVED_FOR_EXPORT: { label: "Released", tone: "emerald", step: 6 },
  VERIFICATION_INCOMPLETE: { label: "Check could not run", tone: "rose", step: 4 },
  QUARANTINED: { label: "Could not process", tone: "rose", step: 1 },
  SHREDDED: { label: "Crypto-shredded", tone: "slate", step: 7 },
};

export const OUTCOME_META: Record<string, { label: string; tone: string }> = {
  PASSED_REQUIRED_CHECKS: { label: "Passed required checks", tone: "emerald" },
  LEAK_DETECTED: { label: "Leak detected", tone: "rose" },
  HITL_REQUIRED: { label: "Human review required", tone: "amber" },
  VERIFICATION_INCOMPLETE: { label: "Check could not run", tone: "rose" },
};

export const ROLE_LABEL: Record<string, string> = {
  clinician: "Clinician",
  reviewer: "Privacy reviewer",
  privacy_officer: "Privacy officer",
  admin: "Platform admin",
  auditor: "Auditor",
};
