// The CLI and focused checks inspect the same production sources without an application install.
import { copyFileSync, globSync, mkdirSync, readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const project = fileURLToPath(new URL("../../../", import.meta.url));

export function copyDesignSources(root) {
  const web = "packages/maxitor/maxitor-core/web";
  const catalog = web + "/components/design-system";
  const mockup = "specs/084-notes-draft-published/mockup/index.html";
  const paths = new Set([mockup, "scripts/sync-status-disks.mjs", "scripts/sync-mockup-icons.mjs",
    web + "/scripts/check-tokens.mjs", "packages/maxitor-panel/tests/button.test.ts"]);
  for (const pattern of [
    "docs/design-system/*.md", catalog + "/catalog/*.json", catalog + "/*.{ts,tsx}",
    web + "/app/(examples)/**/page.tsx", web + "/tests/design-system-*.test.ts",
    "packages/maxitor-{tokens,panel}/package.json", "packages/maxitor-panel/src/**/*",
    "packages/maxitor-tokens/*.{css,ts,js}", web + "/components/{scale,frame}/**/*",
    "packages/{gnomon-graph-viewer,maxitor/maxitor-web/client}/src/**/*.{tsx,ts,css}",
  ]) {
    for (const path of globSync(pattern, {cwd: project, withFileTypes: true})) {
      if (path.isFile()) paths.add(join(path.parentPath, path.name).slice(project.length));
    }
  }
  for (const path of [...paths].filter(path => path.endsWith(".json") && path.startsWith(catalog))) {
    for (const entry of JSON.parse(readFileSync(join(project, path), "utf8")).entries) {
      for (const {path} of entry.sources) {
        if (!path.startsWith("packages/") || path.split("/").includes("..")) throw Error("Invalid production source " + path);
        paths.add(path);
      }
    }
  }
  for (const path of paths) {
    mkdirSync(dirname(join(root, path)), {recursive: true});
    copyFileSync(join(project, path), join(root, path));
  }
}
