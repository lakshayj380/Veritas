import type { DocDetail } from "./types";

export const ACTIVE_STATES = ["RECEIVED", "PROCESSING", "PROTECTING"];
export type StageState = "done" | "pending" | "active" | "waiting" | "failed";
export interface ProcessingStage { name: string; state: StageState; detail: string }

/** Derive only what the document API actually reports; it has no per-stage percentages. */
export function processingStages(d: DocDetail): ProcessingStage[] {
  const analyzed = Object.keys(d.summary ?? {}).length > 0;
  const version = d.current_version > 0;
  const review = d.state === "REVIEW_PENDING";
  const failedAnalysis = d.state === "QUARANTINED";
  const failedProtection = d.state === "VERIFICATION_INCOMPLETE";
  return [
    { name: "Upload", state: "done", detail: "Received" },
    { name: "OCR extraction", state: analyzed ? "done" : "pending", detail: analyzed ? "Extraction complete" : d.state === "PROCESSING" ? "Stage not reported" : failedAnalysis ? "Outcome not reported" : "Waiting" },
    { name: "Detect PII", state: analyzed ? "done" : "pending", detail: analyzed ? "Detection complete" : d.state === "PROCESSING" ? "Stage not reported" : failedAnalysis ? "Outcome not reported" : "Waiting" },
    { name: "Redact", state: version ? "done" : d.state === "PROTECTING" ? "active" : review ? "waiting" : "pending", detail: version ? "Output created" : failedProtection ? "Outcome not reported" : d.state === "PROTECTING" ? "Protection and verification" : review ? "Review required" : "Waiting" },
    { name: "Verify", state: d.verification ? d.verification.outcome === "PASSED_REQUIRED_CHECKS" ? "done" : d.verification.outcome === "HITL_REQUIRED" ? "waiting" : "failed" : "pending", detail: d.verification ? "Results available" : failedProtection ? "Outcome not reported" : d.state === "PROTECTING" ? "Stage not reported" : "Waiting" },
  ];
}
