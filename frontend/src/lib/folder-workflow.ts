import type { DocDetail, Finding } from "./types";

type WorkflowDocument = Pick<DocDetail, "state" | "current_version" | "versions" | "verification" | "can">;
export type FolderWorkflowResult = { approved: boolean; reason?: string };
export interface FolderWorkflowApi {
  document: (id: string) => Promise<WorkflowDocument>;
  findings: (id: string) => Promise<Finding[]>;
  confirm: (id: string, version: number, findingIds: string[]) => Promise<void>;
  redact: (id: string, version: number, sha256: string) => Promise<void>;
  approve: (id: string, version: number) => Promise<void>;
  pause: (attempt: number) => Promise<void>;
}

/** Review and approve one uploaded record using the same checked endpoints as the manual batch actions. */
export async function processFolderRecord(id: string, api: FolderWorkflowApi): Promise<FolderWorkflowResult> {
  const wait = async () => {
    const deadline = Date.now() + 240_000;
    let attempt = 0;
    while (true) {
      const doc = await api.document(id);
      if (!["RECEIVED", "PROCESSING", "PROTECTING"].includes(doc.state)) return doc;
      if (Date.now() >= deadline) throw new Error("Processing is taking longer than expected; check this record before resuming.");
      await api.pause(attempt++);
    }
  };

  let doc = await wait();
  if (doc.state === "REVIEW_PENDING") {
    const ids = (await api.findings(id)).filter((finding) => finding.review === "pending").map((finding) => finding.id);
    if (!ids.length || ids.length > 2000) return { approved: false, reason: "Pending findings need individual review." };
    await api.confirm(id, doc.current_version, ids);
    doc = await wait();
  }
  if (doc.state === "HITL_PENDING") {
    const version = doc.versions.find((entry) => entry.number === doc.current_version);
    if (!version || !doc.verification?.issues.length) return { approved: false, reason: "Verifier flags need individual review." };
    await api.redact(id, version.number, version.sha256);
    doc = await wait();
  }
  if (doc.state === "APPROVED_FOR_EXPORT") return { approved: true };
  if (doc.state !== "AWAITING_APPROVAL") return { approved: false, reason: `Needs attention (${doc.state}).` };
  if (!doc.can.approve) return { approved: false, reason: "Approval is not permitted for this account or workspace." };
  await api.approve(id, doc.current_version);
  return { approved: true };
}
