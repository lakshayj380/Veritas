export type ApprovalTarget = { id: string; name: string; version: number };
export type ApprovalFailure = ApprovalTarget & { message: string };
export type ApprovalProgress = { total: number; attempted: number; approved: number; failures: ApprovalFailure[]; stopped: boolean; stopReason?: string };

/** Stop on session, transport, or server failures; document-specific conflicts can be skipped. */
function stopBatch(error: unknown): boolean {
  if (!error || typeof error !== "object" || !("status" in error)) return true;
  const status = Number(error.status);
  const message = error instanceof Error ? error.message : "";
  return status === 0 || status === 401 || status === 405 || status === 422 || status === 429 || status >= 500
    || (status === 403 && !message.toLowerCase().includes("second person"))
    || (status === 404 && message === "Not Found");
}

export async function approveBatch(
  targets: ApprovalTarget[],
  approve: (target: ApprovalTarget) => Promise<void>,
  shouldStop: () => boolean,
  onProgress: (progress: ApprovalProgress) => void,
): Promise<ApprovalProgress> {
  let approved = 0;
  const failures: ApprovalFailure[] = [];
  let attempted = 0;
  let stopReason: string | undefined;
  for (const target of targets) {
    if (shouldStop()) break;
    try {
      await approve(target);
      approved++;
    } catch (error) {
      const message = error instanceof Error ? error.message : "Approval failed";
      failures.push({ ...target, message });
      if (stopBatch(error)) stopReason = message;
    }
    attempted++;
    if (attempted % 10 === 0 || attempted === targets.length || stopReason) {
      onProgress({ total: targets.length, attempted, approved, failures: [...failures], stopped: false, stopReason });
    }
    if (stopReason) break;
  }
  return { total: targets.length, attempted, approved, failures, stopped: attempted < targets.length, stopReason };
}
