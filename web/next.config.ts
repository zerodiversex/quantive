import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  experimental: {
    // A sample classify reads filings and can run past the 30s proxy default.
    proxyTimeout: 180_000,
  },
  async rewrites() {
    return [
      {
        source: "/quantive-api/:path*",
        destination: "http://127.0.0.1:8000/:path*",
      },
    ];
  },
  cacheComponents: true,
  partialPrefetching: true,
  reactCompiler: true,
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
