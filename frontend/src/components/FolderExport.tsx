import { useMemo, useState } from "react";
import { zipSync } from "fflate";
import { api } from "../lib/api";
import { outputPath } from "../lib/folder-path";
import type { DocRow } from "../lib/types";
import { Alert, Button, Card, Field, inputCls } from "./ui";
import { useUploadQueue } from "./Upload";

type DirectoryPickerWindow = Window & { showDirectoryPicker?: (options?: { mode: "readwrite" }) => Promise<FileSystemDirectoryHandle> };

export function FolderExport({ docs }: { docs: DocRow[] | null }) {
  const { folderRecords, setFolderRecords } = useUploadQueue();
  const [recipient, setRecipient] = useState("");
  const [purpose, setPurpose] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [errors, setErrors] = useState<string[]>([]);
  const picker = (window as DirectoryPickerWindow).showDirectoryPicker;
  const available = useMemo(() => {
    const approvedIds = new Set((docs ?? []).filter((doc) => doc.state === "APPROVED_FOR_EXPORT").map((doc) => doc.id));
    return folderRecords.filter((record) => approvedIds.has(record.id));
  }, [docs, folderRecords]);
  if (!folderRecords.length) return null;

  const run = async (destination: "zip" | "folder") => {
    if (busy || recipient.trim().length < 2 || !available.length) return;
    let root: FileSystemDirectoryHandle | undefined;
    if (destination === "folder") {
      try { root = await picker?.call(window, { mode: "readwrite" }); if (!root) return; }
      catch (error) { if (error instanceof DOMException && error.name === "AbortError") return; setErrors([error instanceof Error ? error.message : "Could not open the output folder."]); return; }
    }
    setBusy(true); setMessage(""); setErrors([]);
    const failures: string[] = [];
    const files: Record<string, Uint8Array> = Object.create(null);
    let saved = 0;
    for (const record of available) {
      try {
        outputPath(record.path, "placeholder");
        const created = await api.post<{ id: string }>(`/api/documents/${encodeURIComponent(record.id)}/exports`, { recipient: recipient.trim(), purpose: purpose.trim() });
        const response = await fetch(`/api/documents/exports/${encodeURIComponent(created.id)}/download`, { credentials: "same-origin" });
        if (!response.ok) { let detail = response.statusText; try { const data = await response.json(); if (typeof data.detail === "string") detail = data.detail; } catch { /* Keep HTTP status. */ } throw new Error(detail || `HTTP ${response.status}`); }
        const name = response.headers.get("content-disposition")?.match(/filename="([^"]+)"/)?.[1] || `medshield-${record.id}`;
        const parts = outputPath(record.path, name);
        parts.pop();
        const data = new Uint8Array(await response.arrayBuffer());
        if (root) {
          let directory = root;
          for (const part of parts) directory = await directory.getDirectoryHandle(part, { create: true });
          try { await directory.getFileHandle(name); throw new Error("An output file already exists; it was not overwritten."); }
          catch (error) { if (!(error instanceof DOMException && error.name === "NotFoundError")) throw error; }
          const handle = await directory.getFileHandle(name, { create: true });
          const writable = await handle.createWritable();
          try { await writable.write(new Blob([data])); await writable.close(); }
          catch (error) { await writable.abort(); throw error; }
        } else {
          const path = [...parts, name].join("/");
          if (path in files) throw new Error("Duplicate output path");
          files[path] = data;
        }
        saved++;
      } catch (error) { failures.push(`${record.path}: ${error instanceof Error ? error.message : "Export failed"}`); }
    }
    try {
      if (destination === "zip" && saved) {
        const archive = zipSync(files, { level: 0 });
        const url = URL.createObjectURL(new Blob([archive], { type: "application/zip" }));
        const link = document.createElement("a"); link.href = url; link.download = "medsecure-protected.zip"; link.click();
        setTimeout(() => URL.revokeObjectURL(url), 5000);
      }
      setMessage(`${saved} file${saved === 1 ? "" : "s"} exported. ${folderRecords.length - available.length} not yet approved or unavailable.`);
    } catch (error) { failures.push(`Could not create ZIP: ${error instanceof Error ? error.message : "Unknown error"}`); }
    setErrors(failures); setBusy(false);
  };

  return <Card title="Folder exports" subtitle={`${available.length} of ${folderRecords.length} uploaded folder files are approved and available.`}>
    <p className="mb-3 text-xs text-muted">Only approved files can be exported. Subfolders are preserved. Folder paths and document IDs are kept in this browser tab until cleared; file contents are not stored here.</p>
    <div className="space-y-3"><Field label="Recipient"><input className={inputCls} value={recipient} onChange={(e) => setRecipient(e.target.value)} maxLength={200} placeholder="Who is this for?" /></Field>
      <Field label="Purpose (optional)"><input className={inputCls} value={purpose} onChange={(e) => setPurpose(e.target.value)} maxLength={300} /></Field>
      <div className="flex flex-wrap gap-2"><Button variant="primary" disabled={!available.length || recipient.trim().length < 2 || busy} onClick={() => void run("zip")}>Download ZIP</Button>
        {picker && <Button disabled={!available.length || recipient.trim().length < 2 || busy} onClick={() => void run("folder")}>Save to folder</Button>}
        <Button disabled={busy} onClick={() => { setFolderRecords([]); setMessage(""); setErrors([]); }}>Clear folder list</Button></div>
      {busy && <p className="text-sm text-muted" role="status">Preparing protected exports…</p>}{message && <p className="text-sm text-fg2" role="status">{message}</p>}
      {errors.length > 0 && <Alert><span>Some files could not be exported:</span><ul className="mt-2 list-disc pl-5">{errors.map((error, i) => <li key={i} className="break-all">{error}</li>)}</ul></Alert>}
    </div>
  </Card>;
}
