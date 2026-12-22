// Typed calls to the backend. Every request goes to /backend/..., which Next.js
// forwards to FastAPI (see next.config.ts). The types mirror the Pydantic models
// in backend/src/api; keep them in sync when the API changes.

export type Course = {
  id: string;
  name: string;
  exam_date: string | null;
  daily_minutes: number;
};

export type DocumentKind = "notes" | "past_paper" | "question_set";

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

export type QaStatus = "queued" | "running" | "done" | "failed";

export type QaSetSummary = {
  id: string;
  title: string;
  mode: "questions" | "generate";
  status: QaStatus;
  error: string | null;
  total: number; // 0 while a "generate" set is still writing its questions
  answered: number;
  created_at: string;
};

export type QaItem = {
  id: string;
  question: string;
  marks: number;
  answer: string | null; // null = not answered yet
  from_notes: boolean | null;
  sources: { document_id: string; filename: string; page: number }[] | null;
};

export type QaSet = QaSetSummary & { items: QaItem[] };

export type QaSetIn =
  | { title: string; mode: "questions"; questions: { question: string; marks: number }[] }
  | {
      title: string;
      mode: "generate";
      marks: number;
      count: number;
      document_ids: string[] | null; // null = all notes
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

  listQaSets: (courseId: string) => request<QaSetSummary[]>(`/courses/${courseId}/qa`),

  createQaSet: (courseId: string, body: QaSetIn) =>
    request<QaSet>(`/courses/${courseId}/qa`, json(body)),

  getQaSet: (courseId: string, setId: string) =>
    request<QaSet>(`/courses/${courseId}/qa/${setId}`),

  resumeQaSet: (courseId: string, setId: string) =>
    request<QaSet>(`/courses/${courseId}/qa/${setId}/resume`, { method: "POST" }),
};
