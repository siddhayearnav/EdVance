import type { NextConfig } from "next";

// The browser talks only to the Next.js origin; /api/* is proxied to FastAPI so the
// httpOnly session cookie stays first-party and no backend URL is exposed to the client.
// On Vercel, vercel.json routes /api/* to the backend before it reaches Next.js, and Vercel packages the build itself.
const onVercel = Boolean(process.env.VERCEL);
const BACKEND_URL = process.env.BACKEND_URL || "http://localhost:8000";

const nextConfig: NextConfig = {
  output: onVercel ? undefined : "standalone",
  poweredByHeader: false,
  // The default of 10 MB cuts off a file at the API's own 10 MB limit. Keep this above MAX_UPLOAD_MB; the API refuses larger ones.
  experimental: { proxyClientMaxBodySize: "20mb" },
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
          { key: "Content-Security-Policy", value: "object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'self'" },
          { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=()" },
        ],
      },
    ];
  },
};

export default nextConfig;
