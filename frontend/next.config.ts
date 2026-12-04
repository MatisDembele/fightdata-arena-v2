import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  async redirects() {
    return [
      // /fighters is our own frame-data page (it replaced the UFD link): never redirect it to UFD again.
      // Renamed routes — keep old URLs working (bookmarks/SEO) with a permanent (308) redirect.
      { source: '/frame-data', destination: '/guide',     permanent: true },
      { source: '/challenges', destination: '/challenge', permanent: true },
    ]
  },
};

export default nextConfig;
