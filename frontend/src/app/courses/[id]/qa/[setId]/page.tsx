import { Suspense } from "react";

import { QaView } from "@/components/QaView";

// Same pattern as the course page: the ids come from the URL, so the part that
// reads them sits inside Suspense (required with cacheComponents).
export default function QaSetPage() {
  return (
    <Suspense fallback={<p className="text-stone-500">Loading Q&amp;A…</p>}>
      <QaView />
    </Suspense>
  );
}
