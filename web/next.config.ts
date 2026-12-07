import path from "node:path";
import type { NextConfig } from "next";

const apiOrigin = (process.env.QUANTIVE_API_ORIGIN || "http://127.0.0.1:8000").replace(/\/$/, "");
const appRoot = path.join(__dirname);

const nextConfig: NextConfig = {
  experimental: {
    // A six-name sample takes several minutes. The proxy default closes it at 30s.
    proxyTimeout: 1_800_000,
  },
  async rewrites() {
    // Local next dev only. On Vercel, vercel.json routes /quantive-api to the app service.
    return [
      {
        source: "/quantive-api/:path*",
        destination: `${apiOrigin}/:path*`,
      },
    ];
  },
  cacheComponents: true,
  partialPrefetching: true,
  reactCompiler: true,
  outputFileTracingRoot: appRoot,
  turbopack: {
    root: appRoot,
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
