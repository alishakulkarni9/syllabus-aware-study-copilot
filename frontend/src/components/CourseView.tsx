"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";

import { AskPanel } from "@/components/AskPanel";
import { Materials } from "@/components/Materials";
import { SyllabusPanel } from "@/components/SyllabusPanel";
import { ErrorBox, formatDate } from "@/components/ui";
import { type ApiError, api, type Course, type StudyDocument } from "@/lib/api";

export function CourseView() {
  const { id } = useParams<{ id: string }>();
  const [course, setCourse] = useState<Course | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [documents, setDocuments] = useState<StudyDocument[]>([]);
  const [tab, setTab] = useState<"ask" | "syllabus">("ask");

  const readyCount = documents.filter((d) => d.status === "ready").length;
  // Changes only when a document is added or changes status: tells the Syllabus
  // panel to reload (e.g. a syllabus uploaded from Materials has been processed).
  const documentsKey = documents.map((d) => `${d.id}:${d.status}`).join(",");

  useEffect(() => {
    api.getCourse(id).then(setCourse, (caught: ApiError) =>
      setError(
        // 404 covers "doesn't exist" AND "someone else's" (the API never says which).
        caught.status === 404 ? "This course doesn't exist, or it isn't yours." : caught.message,
      ),
    );
  }, [id]);

  if (error) {
    return (
      <div className="space-y-4">
        <ErrorBox message={error} />
        <Link href="/" className="text-sm text-brand-600 hover:underline">
          ← Back to your courses
        </Link>
      </div>
    );
  }
  if (!course) return <p className="text-stone-500">Loading course…</p>;

  return (
    <div className="space-y-6">
      <div>
        <Link href="/" className="text-sm text-stone-500 hover:text-brand-600">
          ← All courses
        </Link>
        <h1 className="mt-2 text-2xl font-semibold">{course.name}</h1>
        {course.exam_date && (
          <p className="mt-1 text-stone-500">
            Exam on {formatDate(course.exam_date)} · {daysUntil(course.exam_date)}
          </p>
        )}
      </div>

      <div className="grid items-start gap-6 lg:grid-cols-[2fr_3fr]">
        {/* Sticky + its own scroll: uploads stay on screen however long the chat gets. */}
        <div className="lg:sticky lg:top-6 lg:max-h-[calc(100vh-3rem)] lg:overflow-y-auto">
          <Materials courseId={course.id} onDocumentsChange={setDocuments} />
        </div>
        <div className="space-y-3">
          <div className="flex gap-1 rounded-lg bg-stone-100 p-1" role="tablist">
            <TabButton active={tab === "ask"} onClick={() => setTab("ask")}>
              Ask your notes
            </TabButton>
            <TabButton active={tab === "syllabus"} onClick={() => setTab("syllabus")}>
              Syllabus & coverage
            </TabButton>
          </div>
          {/* Both stay mounted (just hidden), so switching tabs keeps the chat. */}
          <div hidden={tab !== "ask"}>
            <AskPanel courseId={course.id} hasNotes={readyCount > 0} />
          </div>
          <div hidden={tab !== "syllabus"}>
            <SyllabusPanel courseId={course.id} refreshKey={documentsKey} />
          </div>
        </div>
      </div>
    </div>
  );
}

function TabButton({
  active,
  onClick,
  children,
}: {
  active: boolean;
  onClick: () => void;
  children: React.ReactNode;
}) {
  return (
    <button
      role="tab"
      aria-selected={active}
      onClick={onClick}
      className={`flex-1 rounded-md px-3 py-1.5 text-sm font-medium transition ${
        active ? "bg-white text-brand-700 shadow-sm" : "text-stone-500 hover:text-stone-800"
      }`}
    >
      {children}
    </button>
  );
}

function daysUntil(isoDate: string): string {
  const today = new Date();
  today.setHours(0, 0, 0, 0);
  const days = Math.round((new Date(`${isoDate}T00:00:00`).getTime() - today.getTime()) / 86_400_000);
  if (days > 1) return `${days} days to go`;
  if (days === 1) return "tomorrow";
  if (days === 0) return "today";
  return "already passed";
}
