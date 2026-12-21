import { Suspense } from "react";

import { CourseView } from "@/components/CourseView";

// The course id comes from the URL, which isn't known when Next.js prerenders the
// page shell. Suspense gives it something to show until the id is available
// (required with cacheComponents; see next-prerender-client-hook in the Next docs).
export default function CoursePage() {
  return (
    <Suspense fallback={<p className="text-stone-500">Loading course…</p>}>
      <CourseView />
    </Suspense>
  );
}
