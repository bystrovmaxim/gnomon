import type { NextConfig } from "next";

const config: NextConfig = {
  basePath: "/p/diagram_b",
  output: "standalone",
  transpilePackages: ["@maxitor/panel", "@maxitor/tokens"],
};

export default config;
