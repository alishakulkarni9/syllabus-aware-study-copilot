"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import {
  ErrorBox,
  card,
  formatDate,
  input,
  primaryButton,
  secondaryButton,
} from "@/components/ui";
import { api, type Course } from "@/lib/api";

export default function HomePage() {
  const router = useRouter();
  const [courses, setCourses] = useState<Course[] | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [showForm, setShowForm] = useState(false);

  useEffect(() => {
    api.listCourses().then(setCourses, (error: Error) => setLoadError(error.message));
  }, []);

  return (
    <div className="space-y-8">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold">Your courses</h1>
          <p className="mt-1 text-stone-500">
            One course per subject: its notes, syllabus and past papers live together.
          </p>
        </div>
        {!showForm && (
          <button onClick={() => setShowForm(true)} className={primaryButton}>
            + New course
          </button>
        )}
      </div>

      {showForm && (
        <NewCourseForm
          onCancel={() => setShowForm(false)}
          onCreated={(course) => router.push(`/courses/${course.id}`)}
        />
      )}

      {loadError && <ErrorBox message={loadError} />}

      {courses === null && !loadError && <p className="text-stone-500">Loading…</p>}

      {courses?.length === 0 && !showForm && (
        <div className="rounded-xl border border-dashed border-stone-300 bg-white p-10 text-center">
          <p className="font-medium">No courses yet</p>
          <p className="mt-1 text-stone-500">Create one, then upload your notes as PDFs.</p>
        </div>
      )}

      {courses && courses.length > 0 && (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {courses.map((course) => (
            <Link
              key={course.id}
              href={`/courses/${course.id}`}
              className="rounded-xl border border-stone-200 bg-white p-5 shadow-sm transition hover:border-brand-300 hover:shadow"
            >
              <p className="font-semibold">{course.name}</p>
              <p className="mt-2 text-sm text-stone-500">
                {course.exam_date ? `Exam on ${formatDate(course.exam_date)}` : "No exam date set"}
              </p>
            </Link>
          ))}
        </div>
      )}
    </div>
  );
}

function NewCourseForm({
  onCancel,
  onCreated,
}: {
  onCancel: () => void;
  onCreated: (course: Course) => void;
}) {
  const [name, setName] = useState("");
  const [examDate, setExamDate] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setSaving(true);
    setError(null);
    try {
      onCreated(await api.createCourse(name.trim(), examDate || null));
    } catch (caught) {
      setError((caught as Error).message);
      setSaving(false);
    }
  }

  return (
    <form onSubmit={submit} className={`${card} space-y-4 p-5`}>
      <div className="grid gap-4 sm:grid-cols-[1fr_auto]">
        <label className="block">
          <span className="text-sm font-medium">Course name</span>
          <input
            autoFocus
            required
            maxLength={200}
            value={name}
            onChange={(event) => setName(event.target.value)}
            placeholder="e.g. Operating Systems"
            className={input}
          />
        </label>
        <label className="block">
          <span className="text-sm font-medium">Exam date (optional)</span>
          <input
            type="date"
            value={examDate}
            onChange={(event) => setExamDate(event.target.value)}
            className={input}
          />
        </label>
      </div>
      {error && <ErrorBox message={error} />}
      <div className="flex gap-2">
        <button type="submit" disabled={saving || !name.trim()} className={primaryButton}>
          {saving ? "Creating…" : "Create course"}
        </button>
        <button type="button" onClick={onCancel} className={secondaryButton}>
          Cancel
        </button>
      </div>
    </form>
  );
}

