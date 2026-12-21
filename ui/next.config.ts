import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  output: "standalone",
  experimental: {
    serverSourceMaps: true,
  },
  async rewrites() {
    return [
      {
        source: "/api/:path((?!config|auth).*)*",
        destination: `${process.env.BACKEND_URL || "http://localhost:8001"}/api/:path*`,
      },
    ];
  },
};

export default nextConfig;
