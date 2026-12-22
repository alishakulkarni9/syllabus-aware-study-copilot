"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";

import { Markdown } from "@/components/Markdown";
import { ErrorBox, primaryButton, secondaryButton } from "@/components/ui";
import { type ApiError, api, type Course, type QaItem, type QaSet } from "@/lib/api";

const POLL_MS = 3000;

// A Q&A set as a clean, printable document. "Download PDF" uses the browser's own
// Save-as-PDF (window.print): no PDF library, and every symbol renders exactly as
// on screen. The print styles (print:* classes) hide the buttons and page chrome.
export function QaView() {
  const { id: courseId, setId } = useParams<{ id: string; setId: string }>();
  const [course, setCourse] = useState<Course | null>(null);
  const [qaSet, setQaSet] = useState<QaSet | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [version, setVersion] = useState(0);

  useEffect(() => {
    api.getCourse(courseId).then(setCourse, () => {});
  }, [courseId]);

  // Load the set; while it's still being written, keep refreshing to show progress.
  useEffect(() => {
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout> | undefined;
    async function load() {
      try {
        const latest = await api.getQaSet(courseId, setId);
        if (cancelled) return;
        setQaSet(latest);
        if (latest.status === "queued" || latest.status === "running") {
          timer = setTimeout(load, POLL_MS);
        }
      } catch (caught) {
        if (cancelled) return;
        const apiError = caught as ApiError;
        setError(apiError.status === 404 ? "This Q&A set doesn't exist." : apiError.message);
      }
    }
    load();
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [courseId, setId, version]);

  async function resume() {
    try {
      await api.resumeQaSet(courseId, setId);
      setVersion((v) => v + 1);
    } catch (caught) {
      setError((caught as Error).message);
    }
  }

  if (error) return <ErrorBox message={error} />;
  if (!qaSet) return <p className="text-stone-500">Loading Q&amp;A…</p>;

  const busy = qaSet.status === "queued" || qaSet.status === "running";
  const totalMarks = qaSet.items.reduce((sum, item) => sum + item.marks, 0);

  return (
    <article className="mx-auto max-w-3xl space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3 print:hidden">
        <Link href={`/courses/${courseId}`} className="text-sm text-stone-500 hover:text-brand-600">
          ← Back to {course?.name ?? "the course"}
        </Link>
        <div className="flex gap-2">
          {qaSet.status === "failed" && (
            <button onClick={resume} className={secondaryButton}>
              Resume
            </button>
          )}
          <button onClick={() => window.print()} disabled={busy} className={primaryButton}>
            Download PDF
          </button>
        </div>
      </div>

      {busy && (
        <p className="animate-pulse rounded-lg bg-amber-50 px-4 py-3 text-sm text-amber-800 print:hidden">
          {qaSet.total === 0
            ? "Writing the questions from your notes…"
            : `Writing answers… ${qaSet.answered} of ${qaSet.total} done.`}{" "}
          You can leave this page; it keeps going in the background.
        </p>
      )}
      {qaSet.status === "failed" && qaSet.error && (
        <p className="rounded-lg bg-red-50 px-4 py-3 text-sm text-red-700 print:hidden">
          {qaSet.error}
        </p>
      )}

      <header className="border-b-2 border-stone-800 pb-3">
        <p className="text-sm text-stone-500">{course?.name}</p>
        <h1 className="text-2xl font-bold">{qaSet.title}</h1>
        <p className="mt-1 text-sm text-stone-500">
          {qaSet.items.length} questions · {totalMarks} marks ·{" "}
          {qaSet.mode === "generate" ? "questions written from your notes" : "your questions"} ·
          answers from your notes
        </p>
      </header>

      <ol className="space-y-8">
        {qaSet.items.map((item, index) => (
          <QaEntry key={item.id} item={item} number={index + 1} />
        ))}
      </ol>
    </article>
  );
}

function QaEntry({ item, number }: { item: QaItem; number: number }) {
  const sources = item.sources ?? [];
  return (
    // break-inside-avoid: a short answer isn't split across two printed pages.
    <li className="space-y-3 break-inside-avoid-page">
      <div className="flex items-start justify-between gap-4">
        <p className="font-semibold">
          Q{number}. {item.question}
        </p>
        <span className="shrink-0 rounded-full border border-stone-300 px-2 py-0.5 text-xs font-medium">
          {item.marks} marks
        </span>
      </div>

      {item.answer === null ? (
        <p className="text-sm italic text-stone-400">Answer being written…</p>
      ) : (
        <div className="space-y-2 border-l-2 border-stone-200 pl-4">
          {item.from_notes === false && (
            <span className="inline-block rounded-full bg-stone-100 px-2 py-0.5 text-xs font-medium text-stone-600">
              Not from your notes: general knowledge
            </span>
          )}
          <Markdown text={item.answer} sourceCount={sources.length} onCite={() => {}} />
          {sources.length > 0 && (
            <p className="text-xs text-stone-500">
              Sources:{" "}
              {sources.map((s, i) => `[${i + 1}] ${s.filename}, p. ${s.page}`).join(" · ")}
            </p>
          )}
        </div>
      )}
    </li>
  );
}
