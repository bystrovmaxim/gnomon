// Bundle the review in a temporary directory, using the same imports as the running applications.
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { join, resolve, sep } from "node:path";
import { tmpdir } from "node:os";
import { build, preview } from "../../../packages/maxitor/maxitor-web/client/node_modules/vite/dist/node/index.js";

const here = fileURLToPath(new URL(".", import.meta.url));
const root = resolve(here, "../../..");
const client = resolve(root, "packages/maxitor/maxitor-web/client");
const web = resolve(root, "packages/maxitor/maxitor-core/web");
const outDir = join(tmpdir(), "maxitor-123-preview");
const config = {
  root: here, configFile: false, base: "./", publicDir: false, logLevel: "warn",
  esbuild: { jsx: "automatic" },
  build: { outDir, emptyOutDir: true, minify: false, chunkSizeWarningLimit: 16000 },
  preview: { host: "127.0.0.1", port: 41523, strictPort: true },
  plugins: [{
    enforce: "pre",
    name: "production-imports",
    async resolveId(id, importer) {
      if (id.startsWith("@/")) {
        const viewer = importer?.startsWith(client + sep + "src" + sep);
        if (viewer && /^@\/api\/(appInfo|load|history|diagramReader|viewerWorkspace)$/.test(id)) {
          return resolve(here, "drawings-data.ts");
        }
        return this.resolve(resolve(viewer ? client + "/src" : web, id.slice(2)), importer, { skipSelf: true });
      }
      if (id === "next/navigation") return resolve(here, "navigation.ts");
      if (id === "diff") return resolve(root, "packages/maxitor-plugin-template/web/node_modules/diff/libesm/index.js");
      if (id.startsWith("@maxitor/")) {
        const [, pkg, sub] = id.split("/");
        const source = resolve(root, "packages/maxitor-" + pkg);
        const file = JSON.parse(readFileSync(join(source, "package.json"))).exports[sub ? "./" + sub : "."];
        return resolve(source, file.default ?? file);
      }
      if (/^react(?:-dom)?(?:\/|$)/.test(id)) {
        return this.resolve(id, join(web, "package.json"), { skipSelf: true });
      }
      if (id === "gnomon-graph-viewer" || id.startsWith("gnomon-graph-viewer/")) {
        const base = resolve(root, "packages/gnomon-graph-viewer");
        const paths = JSON.parse(readFileSync(join(base, "package.json"))).exports;
        const path = id.replace("gnomon-graph-viewer", ".");
        return this.resolve(join(base, paths[path] ?? path.replace("./source/", "src/")), importer, { skipSelf: true });
      }
      if (/^(?:@hpcc-js|@mui|@emotion|@sigma|graphology|sigma)(?:\/|$)/.test(id)) {
        return this.resolve(id, join(client, "package.json"), { skipSelf: true });
      }
    },
  }],
};
config.worker = { plugins: () => config.plugins };
await build(config);
if (!process.argv.includes("--build")) (await preview(config)).printUrls();
