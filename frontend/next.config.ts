import type { NextConfig } from "next";

// Where the FastAPI backend runs. Locally that's uvicorn on port 8000; on Vercel
// it will be the Render URL, set as an environment variable (no code change).
const BACKEND_URL = process.env.BACKEND_URL ?? "http://127.0.0.1:8000";

const nextConfig: NextConfig = {
  cacheComponents: true,
  partialPrefetching: true,
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
  // The browser only ever talks to this Next.js app. Requests to /backend/... are
  // forwarded to FastAPI. WHY: one origin for the browser = no CORS setup, and
  // login cookies stay simple later.
  async rewrites() {
    return [{ source: "/backend/:path*", destination: `${BACKEND_URL}/:path*` }];
  },
};

export default nextConfig;
