import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  experimental: {
    // A six-name sample takes several minutes. The proxy default closes it at 30s.
    proxyTimeout: 1_800_000,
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
