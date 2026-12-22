import type { NextConfig } from "next";

// Enable standalone output only for Docker builds; keep native Next.js output for Vercel.
const isDockerBuild = process.env.DOCKER_BUILD === "1";

const nextConfig: NextConfig = {
  ...(isDockerBuild ? { output: "standalone" } : {}),
  reactStrictMode: true,
};

export default nextConfig;
