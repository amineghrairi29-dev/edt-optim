import type { NextConfig } from "next";
import createNextIntlPlugin from "next-intl/plugin";

// FastAPI, reached through the Next.js server: same origin for the browser, so no CORS,
// and the SSE stream of step 7b works the same way. 127.0.0.1 rather than localhost
// (on Windows, localhost tries ::1 first and costs ~2 s per connection).
const apiOrigin = process.env.API_ORIGIN ?? "http://127.0.0.1:8000";

const nextConfig: NextConfig = {
  // Off on purpose: the locale is read from a cookie in the root layout (dynamic on every
  // request) and the data is fetched in the browser with TanStack Query. See docs/decisions.md.
  cacheComponents: false,
  // Public timetable pages (students, no account): out of search engines, and the token in
  // their URL never leaves in a Referer. The API sets the same headers on /api/public/*.
  async headers() {
    return [
      {
        source: "/p/:path*",
        headers: [
          { key: "X-Robots-Tag", value: "noindex, nofollow, noarchive" },
          { key: "Referrer-Policy", value: "no-referrer" },
          { key: "X-Content-Type-Options", value: "nosniff" },
          { key: "Content-Security-Policy", value: "frame-ancestors 'none'" },
        ],
      },
    ];
  },
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${apiOrigin}/:path*` }];
  },
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default createNextIntlPlugin("./src/i18n/request.ts")(nextConfig);
