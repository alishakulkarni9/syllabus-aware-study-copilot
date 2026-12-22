"use client";

import { useEffect, useRef, useState } from "react";

import { Markdown } from "@/components/Markdown";
import { card, primaryButton } from "@/components/ui";
import { api, type AskResult, type Source } from "@/lib/api";

type Turn = {
  question: string;
  result?: AskResult;
  error?: string;
};

export function AskPanel({ courseId, hasNotes }: { courseId: string; hasNotes: boolean }) {
  const [turns, setTurns] = useState<Turn[]>([]);
  const [question, setQuestion] = useState("");
  const [asking, setAsking] = useState(false);
  const bottom = useRef<HTMLDivElement>(null);

  // Keep the newest message in view as the conversation grows.
  useEffect(() => {
    bottom.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [turns]);

  async function ask() {
    const text = question.trim();
    if (!text || asking) return;
    setAsking(true);
    setQuestion("");
    setTurns((previous) => [...previous, { question: text }]);
    let update: Partial<Turn>;
    try {
      update = { result: await api.ask(courseId, text) };
    } catch (caught) {
      update = { error: (caught as Error).message };
    }
    // Fill in the answer on the last turn (the one just added).
    setTurns((previous) =>
      previous.map((turn, index) => (index === previous.length - 1 ? { ...turn, ...update } : turn)),
    );
    setAsking(false);
  }

  return (
    // Fixed height on large screens: the conversation scrolls INSIDE the panel, so
    // the page itself never grows and the Materials panel stays in view.
    <section className={`${card} flex min-h-[28rem] flex-col p-5 lg:h-[calc(100vh-14rem)]`}>
      <div className="flex items-start justify-between gap-4">
        <div>
          <h2 className="text-lg font-semibold">Ask your notes</h2>
          <p className="mt-1 text-sm text-stone-500">
            Answers come from your uploaded notes, with the pages they used.
          </p>
        </div>
        {turns.length > 0 && (
          <button
            onClick={() => setTurns([])}
            disabled={asking}
            className="shrink-0 text-sm text-stone-500 hover:text-brand-700 disabled:opacity-50"
          >
            Clear chat
          </button>
        )}
      </div>

      <div className="mt-4 min-h-0 flex-1 space-y-6 overflow-y-auto pr-1">
        {turns.length === 0 && (
          <div className="rounded-lg bg-stone-50 p-4 text-sm text-stone-500">
            {hasNotes
              ? 'Try: "Explain the balance sheet" or "Compare equity and debt in a table".'
              : "Upload a PDF first. You can ask questions once it shows Ready."}
          </div>
        )}
        {turns.map((turn, index) => (
          <div key={index} className="space-y-3">
            <div className="ml-auto w-fit max-w-[85%] rounded-2xl rounded-br-sm bg-brand-600 px-4 py-2 text-sm text-white">
              {turn.question}
            </div>
            {turn.result ? (
              <AnswerCard result={turn.result} />
            ) : turn.error ? (
              <p className="rounded-lg bg-red-50 px-4 py-3 text-sm text-red-700">{turn.error}</p>
            ) : (
              <p className="animate-pulse text-sm text-stone-500">Searching your notes…</p>
            )}
          </div>
        ))}
        <div ref={bottom} />
      </div>

      {!hasNotes && turns.length > 0 && (
        <p className="mt-3 rounded-lg bg-amber-50 px-3 py-2 text-xs text-amber-800">
          This course has no notes ready yet, so answers come from general knowledge. Upload a
          PDF on the left and wait for Ready.
        </p>
      )}

      <form
        className="mt-4 flex gap-2 border-t border-stone-100 pt-4"
        onSubmit={(event) => {
          event.preventDefault();
          ask();
        }}
      >
        <textarea
          value={question}
          onChange={(event) => setQuestion(event.target.value)}
          onKeyDown={(event) => {
            // Enter sends; Shift+Enter adds a new line.
            if (event.key === "Enter" && !event.shiftKey) {
              event.preventDefault();
              ask();
            }
          }}
          rows={2}
          maxLength={1000}
          placeholder="Ask a question about this course… (Enter to send, Shift+Enter for a new line)"
          className="flex-1 resize-none rounded-lg border border-stone-300 px-3 py-2 text-sm outline-none focus:border-brand-500 focus:ring-2 focus:ring-brand-100"
        />
        <button
          type="submit"
          disabled={asking || !question.trim()}
          className={`${primaryButton} self-end`}
        >
          {asking ? "…" : "Ask"}
        </button>
      </form>
    </section>
  );
}

function AnswerCard({ result }: { result: AskResult }) {
  const [openSource, setOpenSource] = useState<number | null>(null);
  const shown = result.sources.find((s) => s.number === openSource);
  // The prompt makes the model start with "Not from your notes:" when the notes don't
  // cover the question. The badge must say so too, never claim "From your notes".
  const general =
    result.sources.length === 0 || /^\s*not from your notes/i.test(result.answer);

  return (
    <div className="space-y-3 rounded-2xl rounded-bl-sm border border-stone-200 p-4">
      {result.degraded ? (
        <span className="inline-block rounded-full bg-amber-100 px-2.5 py-1 text-xs font-medium text-amber-800">
          AI unavailable right now · showing your notes
        </span>
      ) : general ? (
        <span className="inline-block rounded-full bg-stone-100 px-2.5 py-1 text-xs font-medium text-stone-600">
          General knowledge, not from your notes · {result.provider}
        </span>
      ) : (
        <span className="inline-block rounded-full bg-emerald-50 px-2.5 py-1 text-xs font-medium text-emerald-700">
          From your notes · {result.provider}
        </span>
      )}

      <Markdown
        text={result.answer}
        sourceCount={result.sources.length}
        onCite={(n) => setOpenSource(n)}
      />

      {result.sources.length > 0 && (
        <div className="space-y-2 border-t border-stone-100 pt-3">
          <p className="text-xs font-medium text-stone-500">Sources</p>
          <div className="flex flex-wrap gap-2">
            {result.sources.map((source) => (
              <button
                key={source.number}
                onClick={() => setOpenSource(openSource === source.number ? null : source.number)}
                className={`rounded-md border px-2 py-1 text-xs ${
                  openSource === source.number
                    ? "border-brand-500 bg-brand-50 text-brand-700"
                    : "border-stone-200 text-stone-600 hover:border-brand-300"
                }`}
              >
                [{source.number}] {source.filename} · p. {source.page}
              </button>
            ))}
          </div>
          {shown && <SourcePreview source={shown} />}
        </div>
      )}
    </div>
  );
}

function SourcePreview({ source }: { source: Source }) {
  return (
    <blockquote className="rounded-lg border-l-4 border-brand-300 bg-stone-50 px-4 py-3 text-xs leading-relaxed text-stone-700">
      <p className="mb-1 font-medium text-stone-500">
        {source.filename}, page {source.page}
      </p>
      {source.snippet}
    </blockquote>
  );
}
