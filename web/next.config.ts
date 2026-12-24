import type { NextConfig } from "next";

const config: NextConfig = {
  output: process.env.ATLAS_CONTAINER_WEB === "1" ? "standalone" : undefined,
  devIndicators: false,
  poweredByHeader: false,
};
export default config;
