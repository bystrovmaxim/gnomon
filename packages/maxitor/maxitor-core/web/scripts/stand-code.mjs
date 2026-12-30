import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";

/** The code of the newest letter to an address, waiting for it to arrive. */
export async function standCode(outbox, email, after) {
  for (let i = 0; i < 50; i += 1) {
    const letters = readdirSync(outbox)
      .map((name) => join(outbox, name))
      .filter((path) => statSync(path).mtimeMs >= after)
      .sort((a, b) => statSync(b).mtimeMs - statSync(a).mtimeMs);
    for (const path of letters) {
      const text = readFileSync(path, "utf8");
      if (text.includes(`To: ${email}`)) {
        const found = text.match(/^Subject: (\d{3}) (\d{3})/m);
        if (found) return found[1] + found[2];
      }
    }
    await new Promise((r) => setTimeout(r, 200));
  }
  throw new Error(`no letter to ${email} in ${outbox}`);
}
