export type ReviewTarget =
  | { kind: "findings"; id: string; name: string; version: number; finding_ids: string[] }
  | { kind: "flags"; id: string; name: string; version: number; sha256: string; issue_count: number }
  | { kind: "retry"; id: string; name: string; version: number; state: "QUARANTINED" | "VERIFICATION_INCOMPLETE"; updated_at: string };
export type ReviewIssue = { id: string; name: string; message: string };
export type ReviewProgress = {
  total: number; attempted: number; submitted: number; issues: ReviewIssue[];
  stopped: boolean; stopReason?: string; current?: string;
};

/** Check quick jobs promptly, then reduce request frequency for longer jobs. */
export function reviewPollDelay(attempt: number): number {
  return Math.min(1000, [150, 250, 400, 600, 800][attempt] ?? 1000);
}

function isFatal(error: unknown): boolean {
  if (!error || typeof error !== "object" || !("status" in error)) return true;
  const status = Number(error.status);
  const message = error instanceof Error ? error.message : "";
  return status === 0 || status === 401 || status === 403 || status === 405 || status === 422 || status === 429
    || status >= 500 || (status === 404 && message === "Not Found");
}

/** Submit one record at a time and wait for its verification before starting the next. */
export async function reviewBatch(
  targets: ReviewTarget[],
  submit: (target: ReviewTarget) => Promise<void>,
  waitForResult: (target: ReviewTarget, shouldStop: () => boolean) => Promise<string | null>,
  shouldStop: () => boolean,
  onProgress: (progress: ReviewProgress) => void,
): Promise<ReviewProgress> {
  let attempted = 0, submitted = 0;
  let stopReason: string | undefined;
  const issues: ReviewIssue[] = [];
  for (const target of targets) {
    if (shouldStop()) break;
    let accepted = false;
    onProgress({ total: targets.length, attempted, submitted, issues: [...issues], stopped: false, current: target.name });
    try {
      await submit(target);
      accepted = true;
      submitted++;
      onProgress({ total: targets.length, attempted, submitted, issues: [...issues], stopped: false, current: target.name });
      const state = await waitForResult(target, shouldStop);
      if (state && state !== "AWAITING_APPROVAL" && state !== "APPROVED_FOR_EXPORT") {
        issues.push({ id: target.id, name: target.name, message: `Further attention required (${state}).` });
      }
    } catch (error) {
      const message = error instanceof Error ? error.message : "Review failed";
      const uncertain = error && typeof error === "object" && "status" in error && Number(error.status) === 0;
      issues.push({ id: target.id, name: target.name, message: accepted ? `Review submitted, but its processing status is unknown: ${message}` : uncertain ? `${message} The request may have completed; check the record before retrying.` : message });
      if (accepted || isFatal(error)) stopReason = message;
    }
    attempted++;
    onProgress({ total: targets.length, attempted, submitted, issues: [...issues], stopped: false });
    if (stopReason) break;
  }
  return { total: targets.length, attempted, submitted, issues, stopped: !!stopReason || shouldStop() || attempted < targets.length, stopReason };
}
