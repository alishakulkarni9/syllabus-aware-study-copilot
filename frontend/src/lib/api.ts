// Typed calls to the backend. Every request goes to /backend/..., which Next.js
// forwards to FastAPI (see next.config.ts). The types mirror the Pydantic models
// in backend/src/api; keep them in sync when the API changes.

export type Course = {
  id: string;
  name: string;
  exam_date: string | null;
  daily_minutes: number;
};

export type DocumentKind = "notes" | "syllabus" | "past_paper" | "question_set";

export type DocumentStatus = "queued" | "processing" | "ready" | "failed";

export type StudyDocument = {
  id: string;
  filename: string;
  kind: DocumentKind;
  status: DocumentStatus;
  page_count: number | null;
  error: string | null;
};

export type Source = {
  number: number;
  document_id: string;
  filename: string;
  page: number;
  snippet: string;
};

export type AskResult = {
  answer: string;
  sources: Source[];
  provider: string | null;
  degraded: boolean;
};

export type SyllabusStatus =
  | "none"
  | "extracting"
  | "needs_review"
  | "mapping"
  | "confirmed"
  | "failed";

export type TopicSource = { document_id: string; filename: string; page: number };

export type SyllabusUnit = {
  id: string;
  title: string;
  hours: number | null;
  marks: number | null;
  topics: { id: string; title: string; sources: TopicSource[] }[];
};

export type Syllabus = {
  status: SyllabusStatus;
  error: string | null;
  units: SyllabusUnit[];
  covered: number;
  total: number;
};

// What the student sends when saving: same shape, without ids or coverage.
export type SyllabusUnitIn = {
  title: string;
  hours: number | null;
  marks: number | null;
  topics: string[];
};

export class ApiError extends Error {
  // HTTP status, or 0 when the server couldn't be reached at all.
  constructor(
    message: string,
    public status: number,
  ) {
    super(message);
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`/backend${path}`, init);
  } catch {
    throw new ApiError("Can't reach the server. Is the backend running?", 0);
  }
  if (!response.ok) {
    throw new ApiError(await errorMessage(response), response.status);
  }
  return response.json() as Promise<T>;
}

// FastAPI errors look like {"detail": "..."} or, for validation, {"detail": [{msg}]}.
async function errorMessage(response: Response): Promise<string> {
  if (response.status >= 500) {
    return "Something went wrong on the server. Please try again.";
  }
  try {
    const body = await response.json();
    if (typeof body.detail === "string") return body.detail;
    if (Array.isArray(body.detail) && body.detail[0]?.msg) return body.detail[0].msg;
  } catch {
    // not JSON: fall through
  }
  return `Request failed (${response.status})`;
}

const json = (body: unknown): RequestInit => ({
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});

export const api = {
  listCourses: () => request<Course[]>("/courses"),

  getCourse: (courseId: string) => request<Course>(`/courses/${courseId}`),

  createCourse: (name: string, examDate: string | null) =>
    request<Course>("/courses", json({ name, exam_date: examDate || null })),

  listDocuments: (courseId: string) =>
    request<StudyDocument[]>(`/courses/${courseId}/documents`),

  uploadDocuments: (courseId: string, files: File[], kind: DocumentKind) => {
    const form = new FormData();
    files.forEach((file) => form.append("files", file));
    form.append("kind", kind);
    return request<(StudyDocument & { duplicate: boolean })[]>(
      `/courses/${courseId}/documents`,
      { method: "POST", body: form },
    );
  },

  ask: (courseId: string, question: string) =>
    request<AskResult>(`/courses/${courseId}/ask`, json({ question })),

  getSyllabus: (courseId: string) => request<Syllabus>(`/courses/${courseId}/syllabus`),

  saveSyllabus: (courseId: string, units: SyllabusUnitIn[]) =>
    request<Syllabus>(`/courses/${courseId}/syllabus`, {
      ...json({ units }),
      method: "PUT",
    }),
};
