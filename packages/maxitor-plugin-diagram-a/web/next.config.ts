import type { NextConfig } from "next";

const config: NextConfig = {
  basePath: "/p/diagram_a",
  output: "standalone",
  transpilePackages: ["@maxitor/panel", "@maxitor/tokens"],
};

export default config;
