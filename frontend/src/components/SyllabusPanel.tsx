"use client";

import { useEffect, useRef, useState } from "react";

import { ErrorBox, card, input, primaryButton, secondaryButton } from "@/components/ui";
import { api, type Syllabus, type SyllabusUnit, type SyllabusUnitIn } from "@/lib/api";

const POLL_MS = 2500;
const BUSY = new Set(["extracting", "mapping"]);

// `refreshKey` changes whenever the course's documents change (e.g. a syllabus
// uploaded from the Materials panel finished processing), so this panel reloads.
export function SyllabusPanel({ courseId, refreshKey }: { courseId: string; refreshKey: string }) {
  const [syllabus, setSyllabus] = useState<Syllabus | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [editing, setEditing] = useState(false);

  // Load; and while the worker is busy (extracting / mapping), keep checking.
  useEffect(() => {
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout> | undefined;
    async function load() {
      try {
        const latest = await api.getSyllabus(courseId);
        if (cancelled) return;
        setSyllabus(latest);
        setError(null);
        if (BUSY.has(latest.status)) timer = setTimeout(load, POLL_MS);
      } catch (caught) {
        if (!cancelled) setError((caught as Error).message);
      }
    }
    load();
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
    // `syllabus?.status` restarts polling after a save or an upload changes the status.
  }, [courseId, refreshKey, syllabus?.status]);

  const header = (
    <div>
      <h2 className="text-lg font-semibold">Syllabus & coverage</h2>
      <p className="mt-1 text-sm text-stone-500">
        Your units and topics, and which of them your notes cover.
      </p>
    </div>
  );

  if (!syllabus) {
    return (
      <section className={`${card} p-5`}>
        {header}
        <div className="mt-4">
          {error ? <ErrorBox message={error} /> : <p className="text-sm text-stone-500">Loading…</p>}
        </div>
      </section>
    );
  }

  const showEditor = editing || syllabus.status === "needs_review";

  return (
    <section className={`${card} p-5`}>
      {header}
      <div className="mt-4 space-y-4">
        {error && <ErrorBox message={error} />}

        {showEditor ? (
          <SyllabusEditor
            courseId={courseId}
            initial={syllabus.units}
            reviewing={syllabus.status === "needs_review"}
            onSaved={(saved) => {
              setSyllabus(saved);
              setEditing(false);
            }}
            onCancel={editing ? () => setEditing(false) : undefined}
          />
        ) : syllabus.status === "none" || syllabus.status === "failed" ? (
          <GetStarted
            courseId={courseId}
            failure={syllabus.status === "failed" ? syllabus.error : null}
            onUploaded={() => setSyllabus({ ...syllabus, status: "extracting", error: null })}
            onTypeManually={() => setEditing(true)}
          />
        ) : syllabus.status === "extracting" ? (
          <Busy
            title="Reading your syllabus…"
            detail="Finding the units and topics. This usually takes under a minute."
          />
        ) : (
          <>
            {syllabus.status === "mapping" && (
              <Busy title="Checking your notes…" detail="Matching each topic to your notes." />
            )}
            <Coverage syllabus={syllabus} onEdit={() => setEditing(true)} />
          </>
        )}
      </div>
    </section>
  );
}

// ---------- No syllabus yet (or extraction failed) ----------

function GetStarted({
  courseId,
  failure,
  onUploaded,
  onTypeManually,
}: {
  courseId: string;
  failure: string | null;
  onUploaded: () => void;
  onTypeManually: () => void;
}) {
  const fileInput = useRef<HTMLInputElement>(null);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function upload(file: File | undefined) {
    if (!file) return;
    setUploading(true);
    setError(null);
    try {
      await api.uploadDocuments(courseId, [file], "syllabus");
      onUploaded();
    } catch (caught) {
      setError((caught as Error).message);
    } finally {
      setUploading(false);
    }
  }

  return (
    <div className="space-y-4">
      {failure && <ErrorBox message={failure} />}
      {error && <ErrorBox message={error} />}
      <div className="rounded-xl border-2 border-dashed border-stone-300 p-6 text-center">
        <p className="font-medium">Add your syllabus</p>
        <p className="mt-1 text-sm text-stone-500">
          Upload it as a PDF and we&apos;ll find the units and topics for you to check.
        </p>
        <div className="mt-4 flex flex-wrap justify-center gap-2">
          <input
            ref={fileInput}
            type="file"
            accept="application/pdf,.pdf"
            hidden
            onChange={(event) => upload(event.target.files?.[0])}
          />
          <button
            onClick={() => fileInput.current?.click()}
            disabled={uploading}
            className={primaryButton}
          >
            {uploading ? "Uploading…" : "Upload syllabus PDF"}
          </button>
          <button onClick={onTypeManually} className={secondaryButton}>
            Type the topics myself
          </button>
        </div>
      </div>
    </div>
  );
}

function Busy({ title, detail }: { title: string; detail: string }) {
  return (
    <div className="flex items-center gap-3 rounded-lg bg-stone-50 p-4">
      <span className="h-4 w-4 animate-spin rounded-full border-2 border-brand-200 border-t-brand-600" />
      <div>
        <p className="text-sm font-medium">{title}</p>
        <p className="text-xs text-stone-500">{detail}</p>
      </div>
    </div>
  );
}

// ---------- Coverage report ----------

function Coverage({ syllabus, onEdit }: { syllabus: Syllabus; onEdit: () => void }) {
  const percent = syllabus.total ? Math.round((syllabus.covered / syllabus.total) * 100) : 0;
  const mapped = syllabus.status === "confirmed";

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div className="min-w-48 flex-1">
          <p className="text-sm">
            {mapped ? (
              <>
                <span className="font-semibold">
                  {syllabus.covered} of {syllabus.total}
                </span>{" "}
                topics are covered by your notes
              </>
            ) : (
              `${syllabus.total} topics`
            )}
          </p>
          {mapped && (
            <div className="mt-2 h-2 overflow-hidden rounded-full bg-stone-100">
              <div className="h-full rounded-full bg-emerald-500" style={{ width: `${percent}%` }} />
            </div>
          )}
        </div>
        <button onClick={onEdit} className={secondaryButton}>
          Edit topics
        </button>
      </div>

      {syllabus.units.map((unit) => (
        <UnitCoverage key={unit.id} unit={unit} mapped={mapped} />
      ))}
    </div>
  );
}

function UnitCoverage({ unit, mapped }: { unit: SyllabusUnit; mapped: boolean }) {
  return (
    <div className="rounded-lg border border-stone-200">
      <div className="flex flex-wrap items-center gap-2 border-b border-stone-100 bg-stone-50 px-4 py-2.5">
        <p className="text-sm font-semibold">{unit.title}</p>
        {unit.hours != null && <Badge>{unit.hours} hours</Badge>}
        {unit.marks != null && <Badge>{unit.marks} marks</Badge>}
      </div>
      <ul className="divide-y divide-stone-100">
        {unit.topics.map((topic) => {
          const covered = topic.sources.length > 0;
          return (
            <li key={topic.id} className="flex items-start gap-3 px-4 py-2.5">
              <span
                className={`mt-0.5 grid h-5 w-5 shrink-0 place-items-center rounded-full text-[11px] font-bold ${
                  !mapped
                    ? "bg-stone-100 text-stone-400"
                    : covered
                      ? "bg-emerald-100 text-emerald-700"
                      : "bg-brand-50 text-brand-700"
                }`}
                aria-label={!mapped ? "not checked yet" : covered ? "covered" : "not covered"}
              >
                {!mapped ? "·" : covered ? "✓" : "!"}
              </span>
              <div className="min-w-0">
                <p className="text-sm">{topic.title}</p>
                {mapped && (
                  <p className="mt-0.5 text-xs text-stone-500">
                    {covered
                      ? topic.sources.map((s) => `${s.filename} p. ${s.page}`).join(" · ")
                      : "Not found in your notes yet"}
                  </p>
                )}
              </div>
            </li>
          );
        })}
      </ul>
    </div>
  );
}

function Badge({ children }: { children: React.ReactNode }) {
  return (
    <span className="rounded-full bg-white px-2 py-0.5 text-xs text-stone-600 ring-1 ring-stone-200">
      {children}
    </span>
  );
}

// ---------- Review / edit ----------

// Each row gets a stable key so React keeps the right input focused when rows are
// added, removed or moved (array indexes would shift).
let nextKey = 0;
const newKey = () => `row-${nextKey++}`;

type EditTopic = { key: string; title: string };
type EditUnit = {
  key: string;
  title: string;
  hours: string;
  marks: string;
  topics: EditTopic[];
};

function toEditable(units: SyllabusUnit[]): EditUnit[] {
  if (units.length === 0) {
    return [{ key: newKey(), title: "Unit 1", hours: "", marks: "", topics: [{ key: newKey(), title: "" }] }];
  }
  return units.map((unit) => ({
    key: newKey(),
    title: unit.title,
    hours: unit.hours?.toString() ?? "",
    marks: unit.marks?.toString() ?? "",
    topics: unit.topics.map((topic) => ({ key: newKey(), title: topic.title })),
  }));
}

function toSaved(units: EditUnit[]): SyllabusUnitIn[] {
  const number = (value: string) => (value.trim() ? Number.parseInt(value, 10) : null);
  return units
    .map((unit) => ({
      title: unit.title.trim(),
      hours: number(unit.hours),
      marks: number(unit.marks),
      topics: unit.topics.map((t) => t.title.trim()).filter(Boolean),
    }))
    .filter((unit) => unit.title || unit.topics.length > 0);
}

function SyllabusEditor({
  courseId,
  initial,
  reviewing,
  onSaved,
  onCancel,
}: {
  courseId: string;
  initial: SyllabusUnit[];
  reviewing: boolean;
  onSaved: (syllabus: Syllabus) => void;
  onCancel?: () => void;
}) {
  const [units, setUnits] = useState<EditUnit[]>(() => toEditable(initial));
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const updateUnit = (key: string, change: Partial<EditUnit>) =>
    setUnits((all) => all.map((u) => (u.key === key ? { ...u, ...change } : u)));

  function moveUnit(index: number, by: -1 | 1) {
    setUnits((all) => {
      const next = [...all];
      const target = index + by;
      if (target < 0 || target >= next.length) return all;
      [next[index], next[target]] = [next[target], next[index]];
      return next;
    });
  }

  async function save() {
    const cleaned = toSaved(units);
    if (cleaned.some((unit) => !unit.title)) {
      setError("Every unit needs a title.");
      return;
    }
    if (!cleaned.some((unit) => unit.topics.length > 0)) {
      setError("Add at least one topic.");
      return;
    }
    setSaving(true);
    setError(null);
    try {
      onSaved(await api.saveSyllabus(courseId, cleaned));
    } catch (caught) {
      setError((caught as Error).message);
      setSaving(false);
    }
  }

  const topicCount = units.reduce((sum, u) => sum + u.topics.filter((t) => t.title.trim()).length, 0);

  return (
    <div className="space-y-4">
      {reviewing && (
        <p className="rounded-lg bg-amber-50 px-4 py-3 text-sm text-amber-800">
          We found these units and topics in your syllabus. Fix anything that&apos;s wrong, then
          confirm.
        </p>
      )}

      {units.map((unit, unitIndex) => (
        <div key={unit.key} className="space-y-3 rounded-lg border border-stone-200 p-4">
          <div className="flex flex-wrap items-end gap-2">
            <label className="min-w-48 flex-1">
              <span className="text-xs font-medium text-stone-500">Unit {unitIndex + 1}</span>
              <input
                value={unit.title}
                onChange={(e) => updateUnit(unit.key, { title: e.target.value })}
                placeholder="Unit title"
                maxLength={300}
                className={`${input} font-medium`}
              />
            </label>
            <label className="w-20">
              <span className="text-xs font-medium text-stone-500">Hours</span>
              <input
                value={unit.hours}
                onChange={(e) => updateUnit(unit.key, { hours: e.target.value.replace(/\D/g, "") })}
                inputMode="numeric"
                className={input}
              />
            </label>
            <label className="w-20">
              <span className="text-xs font-medium text-stone-500">Marks</span>
              <input
                value={unit.marks}
                onChange={(e) => updateUnit(unit.key, { marks: e.target.value.replace(/\D/g, "") })}
                inputMode="numeric"
                className={input}
              />
            </label>
            <div className="flex gap-1 pb-1">
              <IconButton label="Move unit up" onClick={() => moveUnit(unitIndex, -1)}>
                ↑
              </IconButton>
              <IconButton label="Move unit down" onClick={() => moveUnit(unitIndex, 1)}>
                ↓
              </IconButton>
              <IconButton
                label="Delete unit"
                onClick={() => setUnits((all) => all.filter((u) => u.key !== unit.key))}
              >
                ✕
              </IconButton>
            </div>
          </div>

          <ul className="space-y-2">
            {unit.topics.map((topic) => (
              <li key={topic.key} className="flex items-center gap-2">
                <span className="text-stone-300">•</span>
                <input
                  value={topic.title}
                  onChange={(e) =>
                    updateUnit(unit.key, {
                      topics: unit.topics.map((t) =>
                        t.key === topic.key ? { ...t, title: e.target.value } : t,
                      ),
                    })
                  }
                  placeholder="Topic"
                  maxLength={300}
                  className="flex-1 rounded-md border border-stone-200 px-2.5 py-1.5 text-sm outline-none focus:border-brand-500 focus:ring-2 focus:ring-brand-100"
                />
                <IconButton
                  label="Delete topic"
                  onClick={() =>
                    updateUnit(unit.key, { topics: unit.topics.filter((t) => t.key !== topic.key) })
                  }
                >
                  ✕
                </IconButton>
              </li>
            ))}
          </ul>
          <button
            onClick={() =>
              updateUnit(unit.key, { topics: [...unit.topics, { key: newKey(), title: "" }] })
            }
            className="text-sm font-medium text-brand-700 hover:underline"
          >
            + Add topic
          </button>
        </div>
      ))}

      <button
        onClick={() =>
          setUnits((all) => [
            ...all,
            {
              key: newKey(),
              title: `Unit ${all.length + 1}`,
              hours: "",
              marks: "",
              topics: [{ key: newKey(), title: "" }],
            },
          ])
        }
        className={`${secondaryButton} w-full border-dashed`}
      >
        + Add unit
      </button>

      {error && <ErrorBox message={error} />}

      <div className="flex flex-wrap items-center gap-2 border-t border-stone-100 pt-4">
        <button onClick={save} disabled={saving} className={primaryButton}>
          {saving ? "Saving…" : reviewing ? `Confirm ${topicCount} topics` : "Save topics"}
        </button>
        {onCancel && (
          <button onClick={onCancel} disabled={saving} className={secondaryButton}>
            Cancel
          </button>
        )}
      </div>
    </div>
  );
}

function IconButton({
  label,
  onClick,
  children,
}: {
  label: string;
  onClick: () => void;
  children: React.ReactNode;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      title={label}
      aria-label={label}
      className="grid h-8 w-8 place-items-center rounded-md text-stone-400 hover:bg-stone-100 hover:text-stone-700"
    >
      {children}
    </button>
  );
}
