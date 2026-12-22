import type { NextConfig } from "next";

// The browser talks only to the Next.js origin; /api/* is proxied to FastAPI so the
// httpOnly session cookie stays first-party and no backend URL is exposed to the client.
// On Vercel, vercel.json routes /api/* to the backend before it reaches Next.js, and Vercel packages the build itself.
const onVercel = Boolean(process.env.VERCEL);
const BACKEND_URL = process.env.BACKEND_URL || "http://localhost:8000";

const nextConfig: NextConfig = {
  output: onVercel ? undefined : "standalone",
  poweredByHeader: false,
  turbopack: {
    rules: {
      "*.css": { loaders: ["@tailwindcss/turbopack"], as: "*.css" },
    },
  },
  async rewrites() {
    if (onVercel) return [];
    return [{ source: "/api/:path*", destination: `${BACKEND_URL}/api/:path*` }];
  },
  async headers() {
    return [
      {
        source: "/:path*",
        headers: [
          { key: "X-Frame-Options", value: "SAMEORIGIN" },
          { key: "X-Content-Type-Options", value: "nosniff" },
          { key: "Referrer-Policy", value: "same-origin" },
        ],
      },
    ];
  },
};

export default nextConfig;
