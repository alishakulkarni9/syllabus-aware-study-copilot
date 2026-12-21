"use client";

import { useEffect, useRef, useState } from "react";

import { ErrorBox, card, primaryButton } from "@/components/ui";
import { api, type DocumentKind, type DocumentStatus, type StudyDocument } from "@/lib/api";

// Same limits as the backend (backend/src/api/uploads.py). Checking here too just
// gives a faster, friendlier message; the backend check is the one that counts.
const MAX_FILES = 5;
const MAX_FILE_MB = 25;
const POLL_MS = 2000;

const KIND_LABELS: Record<DocumentKind, string> = {
  notes: "Notes",
  syllabus: "Syllabus",
  past_paper: "Past paper",
  question_set: "Question set",
};

export function Materials({
  courseId,
  onReadyCountChange,
}: {
  courseId: string;
  onReadyCountChange: (count: number) => void;
}) {
  const [documents, setDocuments] = useState<StudyDocument[] | null>(null);
  const [files, setFiles] = useState<File[]>([]);
  const [kind, setKind] = useState<DocumentKind>("notes");
  const [uploading, setUploading] = useState(false);
  const [dragging, setDragging] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const fileInput = useRef<HTMLInputElement>(null);

  // Load the list, and keep refreshing it while the worker is still busy with a file.
  // WHY polling: simple and fine at this scale. Server-Sent Events would push
  // updates instead (BACKLOG).
  useEffect(() => {
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout> | undefined;
    async function load() {
      try {
        const latest = await api.listDocuments(courseId);
        if (cancelled) return;
        setDocuments(latest);
        if (latest.some((d) => d.status === "queued" || d.status === "processing")) {
          timer = setTimeout(load, POLL_MS);
        }
      } catch (caught) {
        if (!cancelled) setError((caught as Error).message);
      }
    }
    load();
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
    // `uploading` flipping back to false after an upload restarts the polling.
  }, [courseId, uploading]);

  useEffect(() => {
    onReadyCountChange(documents?.filter((d) => d.status === "ready").length ?? 0);
  }, [documents, onReadyCountChange]);

  function choose(picked: FileList | null) {
    setError(null);
    setNotice(null);
    const chosen = Array.from(picked ?? []);
    const problem =
      chosen.length > MAX_FILES
        ? `Upload at most ${MAX_FILES} files at a time.`
        : chosen.find((f) => !f.name.toLowerCase().endsWith(".pdf"))
          ? "Only PDF files are supported."
          : chosen.find((f) => f.size > MAX_FILE_MB * 1024 * 1024)
            ? `Each file must be under ${MAX_FILE_MB} MB.`
            : null;
    if (problem) {
      setError(problem);
      setFiles([]);
    } else {
      setFiles(chosen);
    }
  }

  async function upload() {
    setUploading(true);
    setError(null);
    try {
      const results = await api.uploadDocuments(courseId, files, kind);
      const duplicates = results.filter((r) => r.duplicate).length;
      setNotice(
        duplicates > 0
          ? `${duplicates} of these files ${duplicates === 1 ? "was" : "were"} already uploaded, so ${duplicates === 1 ? "it was" : "they were"} skipped.`
          : null,
      );
      setFiles([]);
      if (fileInput.current) fileInput.current.value = "";
    } catch (caught) {
      setError((caught as Error).message);
    } finally {
      setUploading(false);
    }
  }

  return (
    <section className={`${card} p-5`}>
      <h2 className="text-lg font-semibold">Materials</h2>
      <p className="mt-1 text-sm text-stone-500">PDFs with selectable text (scans aren&apos;t supported yet).</p>

      <div
        onClick={() => fileInput.current?.click()}
        onDragOver={(event) => {
          event.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={(event) => {
          event.preventDefault();
          setDragging(false);
          choose(event.dataTransfer.files);
        }}
        className={`mt-4 cursor-pointer rounded-xl border-2 border-dashed p-6 text-center transition ${
          dragging ? "border-brand-500 bg-brand-50" : "border-stone-300 hover:border-brand-400"
        }`}
      >
        <input
          ref={fileInput}
          type="file"
          accept="application/pdf,.pdf"
          multiple
          hidden
          onChange={(event) => choose(event.target.files)}
        />
        {files.length === 0 ? (
          <>
            <p className="font-medium">Drop PDFs here, or click to choose</p>
            <p className="mt-1 text-sm text-stone-500">
              Up to {MAX_FILES} files, {MAX_FILE_MB} MB each
            </p>
          </>
        ) : (
          <ul className="space-y-1 text-sm">
            {files.map((file) => (
              <li key={file.name} className="truncate">
                📄 {file.name} <span className="text-stone-400">({formatSize(file.size)})</span>
              </li>
            ))}
          </ul>
        )}
      </div>

      {files.length > 0 && (
        <div className="mt-3 flex flex-wrap items-center gap-2">
          <select
            value={kind}
            onChange={(event) => setKind(event.target.value as DocumentKind)}
            className="rounded-lg border border-stone-300 bg-white px-3 py-2 text-sm"
            aria-label="What are these files?"
          >
            {Object.entries(KIND_LABELS).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
          <button onClick={upload} disabled={uploading} className={primaryButton}>
            {uploading ? "Uploading…" : `Upload ${files.length} file${files.length > 1 ? "s" : ""}`}
          </button>
        </div>
      )}

      <div className="mt-3 space-y-2">
        {error && <ErrorBox message={error} />}
        {notice && <p className="text-sm text-amber-700">{notice}</p>}
      </div>

      <div className="mt-5">
        {documents === null ? (
          <p className="text-sm text-stone-500">Loading…</p>
        ) : documents.length === 0 ? (
          <p className="text-sm text-stone-500">Nothing uploaded yet.</p>
        ) : (
          <ul className="divide-y divide-stone-100">
            {documents.map((doc) => (
              <li key={doc.id} className="py-3">
                <div className="flex items-center justify-between gap-3">
                  <div className="min-w-0">
                    <p className="truncate text-sm font-medium">{doc.filename}</p>
                    <p className="text-xs text-stone-500">
                      {KIND_LABELS[doc.kind] ?? doc.kind}
                      {doc.page_count ? ` · ${doc.page_count} pages` : ""}
                    </p>
                  </div>
                  <StatusPill status={doc.status} />
                </div>
                {doc.status === "failed" && doc.error && (
                  <p className="mt-1 text-xs text-red-600">{doc.error}</p>
                )}
              </li>
            ))}
          </ul>
        )}
      </div>
    </section>
  );
}

const STATUS_STYLES: Record<DocumentStatus, { label: string; className: string }> = {
  queued: { label: "Queued", className: "bg-stone-100 text-stone-600" },
  processing: { label: "Processing…", className: "bg-amber-100 text-amber-700 animate-pulse" },
  ready: { label: "Ready", className: "bg-emerald-100 text-emerald-700" },
  failed: { label: "Failed", className: "bg-red-100 text-red-700" },
};

function StatusPill({ status }: { status: DocumentStatus }) {
  const style = STATUS_STYLES[status] ?? STATUS_STYLES.queued;
  return (
    <span className={`shrink-0 rounded-full px-2.5 py-1 text-xs font-medium ${style.className}`}>
      {style.label}
    </span>
  );
}

function formatSize(bytes: number): string {
  return bytes > 1024 * 1024 ? `${(bytes / 1024 / 1024).toFixed(1)} MB` : `${Math.ceil(bytes / 1024)} KB`;
}
