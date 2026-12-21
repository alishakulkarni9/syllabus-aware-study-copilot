"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";

import { AskPanel } from "@/components/AskPanel";
import { Materials } from "@/components/Materials";
import { ErrorBox, formatDate } from "@/components/ui";
import { type ApiError, api, type Course } from "@/lib/api";

export function CourseView() {
  const { id } = useParams<{ id: string }>();
  const [course, setCourse] = useState<Course | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [readyCount, setReadyCount] = useState(0);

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
          <Materials courseId={course.id} onReadyCountChange={setReadyCount} />
        </div>
        <AskPanel courseId={course.id} hasNotes={readyCount > 0} />
      </div>
    </div>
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
