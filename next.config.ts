import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // Hide the "N" dev badge in the corner (it only ever shows in `npm run dev`).
  devIndicators: false,
};

export default nextConfig;
