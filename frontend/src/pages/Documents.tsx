import clsx from "clsx";
import { FileText } from "../components/icons";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Alert, Button, Card, Empty, PageHeader, Spinner, StateBadge } from "../components/ui";
import { Uploader, useUploadQueue } from "../components/Upload";
import { FolderExport } from "../components/FolderExport";
import { BulkApproval } from "../components/BulkApproval";
import { BulkReview } from "../components/BulkReview";
import { api } from "../lib/api";
import { useAuth } from "../lib/auth";
import { KIND_LABEL, ago, bytes } from "../lib/format";
import type { DocRow } from "../lib/types";
import { KIND_ICON } from "../lib/document-icons";
import { paginate } from "../lib/pagination";

const BUSY_STATES = ["RECEIVED", "PROCESSING", "PROTECTING"];
const AUD: Record<string, string> = { research: "Research", public: "Publication", internal: "Internal" };
const PAGE_SIZE = 50;
const FILTERS: Record<string, (d: DocRow) => boolean> = {
  all: () => true,
  processing: (d) => BUSY_STATES.includes(d.state),
  saved: (d) => d.current_version > 0,
  attention: (d) => ["REVIEW_PENDING", "HITL_PENDING", "VERIFICATION_INCOMPLETE", "QUARANTINED"].includes(d.state),
  approval: (d) => d.state === "AWAITING_APPROVAL",
  released: (d) => d.state === "APPROVED_FOR_EXPORT",
};

export default function Documents() {
  const { can } = useAuth();
  const { items } = useUploadQueue();
  const [docs, setDocs] = useState<DocRow[] | null>(null);
  const [error, setError] = useState("");
  const [params, setParams] = useSearchParams();
  const [paging, setPaging] = useState<{ view: string | null; page: number }>({ view: null, page: 0 });

  const inFlight = useRef(false);
  const bulkRunning = useRef(false);
  const setBulkRunning = useCallback((working: boolean) => { bulkRunning.current = working; }, []);
  const load = useCallback(async () => {
    if (inFlight.current) return;
    inFlight.current = true;
    try { setDocs(await api.get<DocRow[]>("/api/documents")); setError(""); }
    catch (e) { setError(e instanceof Error ? e.message : "Could not load records"); }
    finally { inFlight.current = false; }
  }, []);
  useEffect(() => {
    void load();
  }, [load]);
  useEffect(() => {
    // Samples may arrive after the first list request, so keep the list fresh.
    const refresh = () => { if (!document.hidden && !bulkRunning.current) void load(); };
    const t = setInterval(refresh, 10000);
    document.addEventListener("visibilitychange", refresh);
    return () => { clearInterval(t); document.removeEventListener("visibilitychange", refresh); };
  }, [load]);

  const view = params.get("view");
  const filter = view && Object.hasOwn(FILTERS, view) ? view : null;
  const counts = useMemo(() => Object.fromEntries(Object.entries(FILTERS).map(([key, matches]) => [key, (docs ?? []).filter(matches).length])), [docs]);
  const shown = useMemo(() => filter ? (docs ?? []).filter(FILTERS[filter]) : [], [docs, filter]);
  const page = paginate(shown, paging.view === filter ? paging.page : 0, PAGE_SIZE);
  const changePage = (next: number) => setPaging({ view: filter, page: next });
  const pendingItems = items.filter((item) => item.status !== "done");
  const pendingFolderItems = pendingItems.filter((item) => item.fromFolder);
  const pendingIndividualItems = pendingItems.filter((item) => !item.fromFolder);

  return (
    <>
      <PageHeader
        eyebrow="Documents"
        title="Records"
        description="Every record you upload, where it is in the process, and what was found."
      />
      {error && <div className="mb-4"><Alert>{error} <Button onClick={load}>Try again</Button></Alert></div>}
      {can("export") && <div className="mb-6"><FolderExport docs={docs} /></div>}
      <div className={clsx("grid items-start gap-6", can("upload") && "xl:grid-cols-[380px_minmax(0,1fr)]")}>
        {can("upload") && <Card className="records-upload-card" kicker="Upload" title="Protect new records"><Uploader compact onUploaded={load} /></Card>}
        <Card padded={false}>
          <div className="flex flex-wrap items-center gap-1 border-b border-line px-4 py-2.5">
            {[["all", "All"], ["processing", "Processing"], ["saved", "Saved"], ["attention", "Needs you"], ["approval", "Ready to approve"], ["released", "Released"]].map(([k, l]) => (
              <button key={k} onClick={() => { setPaging({ view: k, page: 0 }); setParams({ view: k }); }} aria-pressed={filter === k}
                className={clsx("rounded-md px-2.5 py-1 text-xs font-medium", filter === k ? "bg-brand-500/20 text-brand-100 ring-1 ring-inset ring-brand-400/30" : "text-muted hover:bg-white/[0.06]")}>
                {l} <span className="ml-1 tabular-nums opacity-70">{counts[k]}</span>
              </button>
            ))}
            {can("approve") && docs && <div hidden={filter !== "approval"} className="ml-auto py-1"><BulkApproval documents={docs} onDone={() => void load()} onWorkingChange={setBulkRunning} /></div>}
            {can("review") && docs && <div hidden={filter !== "attention"} className="ml-auto py-1"><BulkReview compact available={counts.attention > 0} onDone={() => void load()} onWorkingChange={setBulkRunning} /></div>}
          </div>
          {pendingItems.length > 0 && <div className="border-b border-line px-5 py-3 text-sm text-fg2"><span className="font-medium text-fg">Upload queue</span>{pendingIndividualItems.map((item) => <div key={item.key} className="mt-2 flex flex-wrap justify-between gap-2"><span className="break-all">{item.file.name}</span><span className="text-muted">{item.status === "waiting" ? "Queued" : item.status === "uploading" ? "Uploading" : "Upload failed"}</span></div>)}{pendingFolderItems.length > 0 && <p className="mt-2 text-muted">{pendingFolderItems.length} folder file{pendingFolderItems.length === 1 ? "" : "s"} pending{pendingFolderItems.some((item) => item.status === "error") && ` · ${pendingFolderItems.filter((item) => item.status === "error").length} failed`}. View files in the upload panel for details.</p>}</div>}
          {!docs && error ? null : !docs ? <Spinner /> : !filter && docs.length > 0 ? (
            <Empty icon={<FileText className="h-5 w-5" />} title="Choose a view">Select Saved to see your saved records, or choose another filter.</Empty>
          ) : shown.length === 0 ? (
            <Empty icon={<FileText className="h-5 w-5" />} title={docs.length === 0 ? "No records yet" : "Nothing in this view"}>
              {docs.length === 0 ? "Upload your first record using the upload panel. It is encrypted on arrival and scanned in seconds." : "Try another filter."}
            </Empty>
          ) : (
            <>
            {page.pages > 1 && <RecordPagination page={page.page} pages={page.pages} start={page.start} shown={page.items.length} total={page.total} onChange={changePage} />}
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead className="text-left font-mono text-[10.5px] font-medium uppercase tracking-[0.12em] text-subtle">
                  <tr className="border-b border-line">
                    <th className="px-5 py-2.5">Document</th><th className="px-3 py-2.5">State</th><th className="px-3 py-2.5">For</th>
                    <th className="px-3 py-2.5 text-right">Identifiers</th><th className="px-3 py-2.5">Owner</th><th className="px-5 py-2.5 text-right">Updated</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-line">
                  {page.items.map((d) => {
                    const Icon = KIND_ICON[d.kind] ?? FileText;
                    return (
                      <tr key={d.id} className="hover:bg-white/[0.02]">
                        <td className="px-5 py-3">
                          <Link to={BUSY_STATES.includes(d.state) ? `/playground?document=${encodeURIComponent(d.id)}` : `/documents/${d.id}`} className="flex items-center gap-3">
                            <span className="rounded-lg bg-white/[0.05] p-2 text-muted"><Icon className="h-4 w-4" /></span>
                            <span className="min-w-0">
                              <span className="block max-w-[280px] truncate font-medium text-fg hover:text-brand-200">{d.name}</span>
                              <span className="block text-xs text-muted">{KIND_LABEL[d.kind]} · {bytes(d.size)} · {d.purpose}</span>
                            </span>
                          </Link>
                        </td>
                        <td className="px-3 py-3"><StateBadge state={d.state} />
                          {d.pending_review > 0 && <div className="mt-1 text-xs text-amber-300">{d.pending_review} to review</div>}</td>
                        <td className="px-3 py-3 text-fg2">{AUD[d.policy] ?? d.policy}</td>
                        <td className="px-3 py-3 text-right tabular-nums text-fg2">{d.findings}</td>
                        <td className="whitespace-nowrap px-3 py-3 text-fg2">{d.owner}</td>
                        <td className="whitespace-nowrap px-5 py-3 text-right text-xs text-subtle">{ago(d.updated_at)}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
            {page.pages > 1 && <RecordPagination page={page.page} pages={page.pages} start={page.start} shown={page.items.length} total={page.total} onChange={changePage} />}
            </>
          )}
        </Card>
      </div>
    </>
  );
}

function RecordPagination({ page, pages, start, shown, total, onChange }: {
  page: number; pages: number; start: number; shown: number; total: number; onChange: (page: number) => void;
}) {
  return <nav aria-label="Record pages" className="flex flex-wrap items-center justify-between gap-3 border-t border-line px-5 py-3">
    <span className="text-xs text-muted">Showing {start + 1}–{start + shown} of {total.toLocaleString()} records · Page {page + 1} of {pages}</span>
    <div className="flex flex-wrap items-center gap-2"><Button size="sm" disabled={page === 0} onClick={() => onChange(page - 1)}>Previous</Button><Button size="sm" disabled={page + 1 >= pages} onClick={() => onChange(page + 1)}>Next</Button>
      <form className="flex items-center gap-2" onSubmit={(event) => { event.preventDefault(); const value = Number(new FormData(event.currentTarget).get("page")); if (Number.isInteger(value) && value >= 1 && value <= pages) onChange(value - 1); }}>
        <label className="text-xs text-muted">Page <input key={page} type="number" name="page" min={1} max={pages} defaultValue={page + 1} aria-label="Page number, press Enter to navigate" title="Press Enter to navigate" className="ml-1 w-16 rounded-md border border-line-strong bg-raised px-2 py-1 text-fg" /></label>
      </form>
    </div>
  </nav>;
}
