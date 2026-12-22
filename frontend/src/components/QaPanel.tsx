"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { ErrorBox, card, input, primaryButton, secondaryButton } from "@/components/ui";
import { api, type QaSetSummary, type StudyDocument } from "@/lib/api";

const POLL_MS = 3000;
const MARK_CHOICES = [2, 3, 5, 8, 10, 15];
const MAX_QUESTIONS = 40;

export function QaPanel({ courseId, readyNotes }: { courseId: string; readyNotes: StudyDocument[] }) {
  const [sets, setSets] = useState<QaSetSummary[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [creating, setCreating] = useState(false);
  const [version, setVersion] = useState(0); // bump to reload after create / resume

  // Load the list; keep refreshing while any set is still being written.
  useEffect(() => {
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout> | undefined;
    async function load() {
      try {
        const latest = await api.listQaSets(courseId);
        if (cancelled) return;
        setSets(latest);
        if (latest.some((s) => s.status === "queued" || s.status === "running")) {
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
  }, [courseId, version]);

  async function resume(setId: string) {
    setError(null);
    try {
      await api.resumeQaSet(courseId, setId);
      setVersion((v) => v + 1);
    } catch (caught) {
      setError((caught as Error).message);
    }
  }

  return (
    <section className={`${card} space-y-4 p-5`}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold">Q&amp;A for exams</h2>
          <p className="mt-1 text-sm text-stone-500">
            Exam-style answers written from your notes, sized by marks. Download any set as a PDF.
          </p>
        </div>
        {!creating && (
          <button
            onClick={() => setCreating(true)}
            disabled={readyNotes.length === 0}
            title={readyNotes.length === 0 ? "Upload notes first" : undefined}
            className={primaryButton}
          >
            + New Q&amp;A set
          </button>
        )}
      </div>

      {readyNotes.length === 0 && (
        <p className="rounded-lg bg-amber-50 px-4 py-3 text-sm text-amber-800">
          Upload your notes on the left first. Q&amp;A sets are written from notes that show Ready.
        </p>
      )}

      {creating && (
        <NewSetForm
          courseId={courseId}
          readyNotes={readyNotes}
          onCancel={() => setCreating(false)}
          onCreated={() => {
            setCreating(false);
            setVersion((v) => v + 1);
          }}
        />
      )}

      {error && <ErrorBox message={error} />}

      {sets === null ? (
        <p className="text-sm text-stone-500">Loading…</p>
      ) : sets.length === 0 ? (
        !creating && <p className="text-sm text-stone-500">No Q&amp;A sets yet.</p>
      ) : (
        <ul className="divide-y divide-stone-100 rounded-lg border border-stone-200">
          {sets.map((set) => (
            <SetRow key={set.id} courseId={courseId} set={set} onResume={() => resume(set.id)} />
          ))}
        </ul>
      )}
    </section>
  );
}

function SetRow({
  courseId,
  set,
  onResume,
}: {
  courseId: string;
  set: QaSetSummary;
  onResume: () => void;
}) {
  const percent = set.total ? Math.round((set.answered / set.total) * 100) : 0;
  const busy = set.status === "queued" || set.status === "running";

  return (
    <li className="space-y-2 px-4 py-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="min-w-0">
          <Link
            href={`/courses/${courseId}/qa/${set.id}`}
            className="font-medium hover:text-brand-700 hover:underline"
          >
            {set.title}
          </Link>
          <p className="text-xs text-stone-500">
            {set.mode === "generate" ? "Written from your notes" : "Your questions"} ·{" "}
            {set.total ? `${set.answered} of ${set.total} answered` : "writing questions…"}
          </p>
        </div>
        {set.status === "done" ? (
          <Link
            href={`/courses/${courseId}/qa/${set.id}`}
            className="rounded-lg bg-emerald-50 px-3 py-1.5 text-sm font-medium text-emerald-700 hover:bg-emerald-100"
          >
            Open &amp; download
          </Link>
        ) : set.status === "failed" ? (
          <button onClick={onResume} className={secondaryButton}>
            Resume
          </button>
        ) : (
          <span className="animate-pulse text-xs font-medium text-amber-700">
            {set.status === "queued" ? "Waiting to start…" : "Writing answers…"}
          </span>
        )}
      </div>
      {busy && set.total > 0 && (
        <div className="h-1.5 overflow-hidden rounded-full bg-stone-100">
          <div
            className="h-full rounded-full bg-brand-500 transition-all"
            style={{ width: `${percent}%` }}
          />
        </div>
      )}
      {set.status === "failed" && set.error && (
        <p className="text-xs text-red-700">{set.error}</p>
      )}
    </li>
  );
}

// ---------- New set ----------

// One question per line. Marks can be written at the end: "What is an IPO? [5]",
// "... (10 marks)" or "... - 2 marks". Leading numbering like "1." or "Q3)" is removed.
const MARKS_AT_END = /\s*(?:[[(]\s*(\d{1,2})\s*(?:marks?|m)?\s*[\])]|[-–:]\s*(\d{1,2})\s*marks?)\s*$/i;
const NUMBERING = /^\s*(?:q\s*)?\d{1,3}\s*[.)]\s*|^\s*[-*•]\s*/i;

export function parseQuestions(text: string, defaultMarks: number) {
  return text
    .split("\n")
    .map((line) => line.trim())
    .filter(Boolean)
    .map((line) => {
      const match = line.match(MARKS_AT_END);
      const marks = match ? Number(match[1] ?? match[2]) : defaultMarks;
      const question = line.replace(MARKS_AT_END, "").replace(NUMBERING, "").trim();
      return { question, marks: Math.min(Math.max(marks, 1), 20) };
    })
    .filter((q) => q.question.length >= 3);
}

function NewSetForm({
  courseId,
  readyNotes,
  onCancel,
  onCreated,
}: {
  courseId: string;
  readyNotes: StudyDocument[];
  onCancel: () => void;
  onCreated: () => void;
}) {
  const [mode, setMode] = useState<"questions" | "generate">("questions");
  const [title, setTitle] = useState("");
  const [pasted, setPasted] = useState("");
  const [marks, setMarks] = useState(5);
  const [count, setCount] = useState(10);
  const [chosen, setChosen] = useState<Set<string>>(() => new Set(readyNotes.map((d) => d.id)));
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const parsed = parseQuestions(pasted, marks);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setError(null);
    if (mode === "questions" && parsed.length === 0) return setError("Add at least one question.");
    if (mode === "questions" && parsed.length > MAX_QUESTIONS)
      return setError(`At most ${MAX_QUESTIONS} questions per set.`);
    if (mode === "generate" && chosen.size === 0) return setError("Choose at least one notes file.");

    const fallbackTitle =
      mode === "generate" ? `${count} × ${marks}-mark questions` : `My questions (${parsed.length})`;
    setSaving(true);
    try {
      await api.createQaSet(
        courseId,
        mode === "questions"
          ? { title: title.trim() || fallbackTitle, mode, questions: parsed }
          : {
              title: title.trim() || fallbackTitle,
              mode,
              marks,
              count,
              // every file ticked = null, which the backend reads as "all the notes"
              document_ids: chosen.size === readyNotes.length ? null : [...chosen],
            },
      );
      onCreated();
    } catch (caught) {
      setError((caught as Error).message);
      setSaving(false);
    }
  }

  return (
    <form onSubmit={submit} className="space-y-4 rounded-lg border border-stone-200 bg-stone-50 p-4">
      <div className="flex gap-1 rounded-lg bg-white p-1 ring-1 ring-stone-200">
        {(
          [
            ["questions", "Answer my questions"],
            ["generate", "Write questions from my notes"],
          ] as const
        ).map(([value, label]) => (
          <button
            key={value}
            type="button"
            onClick={() => setMode(value)}
            className={`flex-1 rounded-md px-3 py-1.5 text-sm font-medium ${
              mode === value ? "bg-brand-600 text-white" : "text-stone-600 hover:bg-stone-50"
            }`}
          >
            {label}
          </button>
        ))}
      </div>

      <label className="block">
        <span className="text-sm font-medium">Title (optional)</span>
        <input
          value={title}
          onChange={(e) => setTitle(e.target.value)}
          maxLength={200}
          placeholder="e.g. Unit 2 revision"
          className={input}
        />
      </label>

      {mode === "questions" ? (
        <>
          <label className="block">
            <span className="text-sm font-medium">Questions, one per line</span>
            <textarea
              value={pasted}
              onChange={(e) => setPasted(e.target.value)}
              rows={7}
              placeholder={"1. What is an IPO? [5]\n2. Differentiate between primary and secondary markets (10 marks)\n3. Define SEBI."}
              className={`${input} font-mono text-sm`}
            />
          </label>
          <div className="flex flex-wrap items-center gap-2 text-sm">
            <span>Marks for lines without any:</span>
            <MarksSelect value={marks} onChange={setMarks} />
            <span className="text-stone-500">
              · {parsed.length} question{parsed.length === 1 ? "" : "s"} found
            </span>
          </div>
        </>
      ) : (
        <>
          <div className="flex flex-wrap items-end gap-4">
            <label>
              <span className="block text-sm font-medium">Marks each</span>
              <MarksSelect value={marks} onChange={setMarks} />
            </label>
            <label>
              <span className="block text-sm font-medium">How many questions</span>
              <input
                type="number"
                min={1}
                max={MAX_QUESTIONS}
                value={count}
                onChange={(e) =>
                  setCount(Math.min(MAX_QUESTIONS, Math.max(1, Number(e.target.value) || 1)))
                }
                className={`${input} w-28`}
              />
            </label>
          </div>
          <fieldset>
            <legend className="text-sm font-medium">From these notes</legend>
            <div className="mt-2 space-y-1.5">
              {readyNotes.map((doc) => (
                <label key={doc.id} className="flex items-center gap-2 text-sm">
                  <input
                    type="checkbox"
                    checked={chosen.has(doc.id)}
                    onChange={(e) =>
                      setChosen((previous) => {
                        const next = new Set(previous);
                        if (e.target.checked) next.add(doc.id);
                        else next.delete(doc.id);
                        return next;
                      })
                    }
                    className="accent-brand-600"
                  />
                  {doc.filename}
                </label>
              ))}
            </div>
          </fieldset>
        </>
      )}

      {error && <ErrorBox message={error} />}

      <div className="flex gap-2">
        <button type="submit" disabled={saving} className={primaryButton}>
          {saving ? "Starting…" : "Start"}
        </button>
        <button type="button" onClick={onCancel} className={secondaryButton}>
          Cancel
        </button>
      </div>
      <p className="text-xs text-stone-500">
        Runs in the background, a few questions at a time. You can leave this page; progress is
        saved.
      </p>
    </form>
  );
}

function MarksSelect({ value, onChange }: { value: number; onChange: (marks: number) => void }) {
  return (
    <select
      value={value}
      onChange={(e) => onChange(Number(e.target.value))}
      className="rounded-lg border border-stone-300 bg-white px-3 py-2 text-sm"
    >
      {MARK_CHOICES.map((m) => (
        <option key={m} value={m}>
          {m} marks
        </option>
      ))}
    </select>
  );
}
