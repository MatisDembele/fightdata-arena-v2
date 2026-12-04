import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  async redirects() {
    return [
      // /fighters is OUR frame-data database again (UFD took its SF6 section down, 2026-12-04) — no redirect.
      // Renamed routes — keep old URLs working (bookmarks/SEO) with a permanent (308) redirect.
      { source: '/frame-data', destination: '/guide',     permanent: true },
      { source: '/challenges', destination: '/challenge', permanent: true },
    ]
  },
};

export default nextConfig;
