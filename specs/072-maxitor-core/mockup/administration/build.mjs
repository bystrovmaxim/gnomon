// Build only the local demo. The two server action modules resolve to in-memory fixtures.
import { fileURLToPath } from "node:url";
import path from "node:path";
import {readFileSync} from "node:fs";
import { build } from "../../../../packages/maxitor/maxitor-web/client/node_modules/esbuild/lib/main.js";
const here = path.dirname(fileURLToPath(import.meta.url));
const web = path.resolve(here, "../../../../packages/maxitor/maxitor-core/web");
const panel = path.resolve(web, "../../../maxitor-panel/src");
await build({
  absWorkingDir: here, entryPoints: ["page.jsx"], outfile: "browser.js", bundle: true,
  minify: true, jsx: "automatic", target: "es2022", legalComments: "eof",
  define: { "window.location.origin":"demoMessageOrigin", "process.env.NODE_ENV": '"production"', "process.env.NEXT_PUBLIC_MAXITOR_MARK_UNFRAMED": "undefined" },
  // An inherited file:// document has an opaque origin; the fixture only messages its own parent.
  banner: {js: "const demoMessageOrigin = location.origin === 'null' ? '*' : location.origin;"},
  footer: {js: "/*\n" + readFileSync(path.join(web, "node_modules/react/LICENSE"), "utf8") + "\n*/"},
  nodePaths: [path.join(web, "node_modules")],
  alias: {
    "@/app/users": "./fixtures.js", "@/app/plugins": "./fixtures.js", "@": web,
    "@maxitor/panel": panel, "@maxitor/tokens": path.resolve(panel, "../../maxitor-tokens"),
    "next/navigation": "./navigation.js",
  },
});
