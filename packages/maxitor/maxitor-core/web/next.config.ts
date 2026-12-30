// packages/maxitor/maxitor-core/web/next.config.ts
// The core's application: its pages here, every other /api/** address passed to the core's backend.
import type { NextConfig } from "next";
import { execFileSync } from "node:child_process";
import { join } from "node:path";

// Direct next dev, build and start invocations must verify the same copied renderer as npm scripts.
execFileSync(process.execPath, [join(__dirname, "scripts/check-renderer.mjs")], { stdio: "inherit" });

const backend = process.env.MAXITOR_CORE_API ?? "http://127.0.0.1:8020";

const config: NextConfig = {
  reactStrictMode: true,
  poweredByHeader: false,
  // Next.js's own badge sits at the bottom left of every page in development, over the tree's foot and the shell's
  // bottom bar; the stand shows Maxitor as it is built.
  devIndicators: false,
  // Maxitor's own packages ship their TypeScript and CSS; the application compiles them with its own code.
  transpilePackages: ["@maxitor/panel", "@maxitor/tokens", "gnomon-graph-viewer"],
  turbopack: {
    root: join(__dirname, "../../.."),
    resolveAlias: {
      "@mui/*": "./node_modules/@mui/*",
      "gnomon-graph-viewer": "./node_modules/gnomon-graph-viewer/src/index.ts",
      "gnomon-graph-viewer/workspace": "./node_modules/gnomon-graph-viewer/src/panel.ts",
      "gnomon-graph-viewer/source/*": "./node_modules/gnomon-graph-viewer/src/*",
      "@maxitor/panel": "./node_modules/@maxitor/panel",
      "@maxitor/tokens": "./node_modules/@maxitor/tokens",
      "next/navigation": "./node_modules/next/navigation",
      diff: "./node_modules/diff/libesm/index.js",
    },
  },
  webpack(config) {
    config.resolve.modules.unshift(join(__dirname, "node_modules"));
    return config;
  },
  // A server action's arguments include passwords: the development terminal never prints them.
  logging: { serverFunctions: false },
  // A private plugin's wheel is uploaded through a server action: at most 50 MB, about 67 MB in base64.
  experimental: { serverActions: { bodySizeLimit: "70mb" } },
  async redirects() {
    // The core's own pages live under /w/<code>/core/ (spec 077): the address Settings → Plugins had before leads there.
    return [{ source: "/w/:code/settings/plugins", destination: "/w/:code/core/settings/plugins", permanent: true }];
  },
  async rewrites() {
    // After every route of the application, its dynamic ones too (the sign-in's start and callback): only an address
    // the application does not serve goes to the backend. An afterFiles rewrite would come before the dynamic routes.
    return { beforeFiles: [], afterFiles: [], fallback: [{ source: "/api/:path*", destination: `${backend}/api/:path*` }] };
  },
};

export default config;
