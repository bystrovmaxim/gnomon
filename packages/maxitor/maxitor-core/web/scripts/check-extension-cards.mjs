// Keep the stand's real Notes offer and database untouched. For the legacy offer and two refusal cases,
// supply the same requirement records that the isolated installation checks get from the API.
// Plugins uses Next server actions. Scope the replacement to this page's Notes search and details.
import assert from "node:assert/strict";

export async function checkExtensionCards(page, admin) {
  const card = admin.locator(".mcard").filter({ has: admin.locator(".ptitle", { hasText: /^Notes/ }) });
  const install = { name: "Install", exact: true };
  const details = admin.locator(".panel").filter({ has: admin.locator(".plugin-technical") });

  async function check(message, allowed) {
    const button = card.getByRole("button", install);
    await button.waitFor();
    if (message) await card.getByText(message, { exact: true }).waitFor();
    else assert.equal(await card.getByText(/^Requires /).count(), 0);
    assert.equal(await button.isEnabled(), allowed);
    await card.getByRole("button", { name: "Details" }).click();
    await details.waitFor();
    assert.equal(await details.getByText("Core extensions", { exact: true }).count(), message ? 1 : 0);
    if (message) await details.getByText(message, { exact: true }).waitFor();
    assert.equal(await details.getByRole("button", install).count(), allowed ? 1 : 0);
    const disclosure = details.locator("details.plugin-technical").first();
    assert.equal(await disclosure.getAttribute("open"), null);
    await disclosure.locator("summary").click();
    await disclosure.getByText("SHA-256", { exact: true }).waitFor();
    assert.match(await disclosure.locator(".plugin-digest").innerText(), /^[a-f0-9]{64}$/);
    await details.locator(".pf").getByRole("button", { name: "Close" }).click();
    await details.waitFor({ state: "hidden" });
  }

  const current = /^Requires events .+, installed [0-9]/;
  await check(current, true);
  const search = admin.getByLabel("Search plugins");
  for (const [status, version, expected] of [
    ["legacy", null, null],
    ["extension_missing", null, "Requires probe >=1.0,<2, missing"],
    ["extension_range", "2.0.0", "Requires probe >=1.0,<2, installed 2.0.0"],
  ]) {
    const requirement = { extension: "probe", version: ">=1.0,<2", installed_version: version, status };
    async function serveNotes(route) {
      if (!route.request().headers()["next-action"]) return route.fallback();
      const response = await route.fetch();
      const body = await response.text();
      if (!body.includes("io.github.bystrovmaxim.notes")) return route.fulfill({ response });
      const supplied = body.replace(/"extension_requirements":\[\{[^\]]*"extension":"events"[^\]]*\}\]/g,
        '"extension_requirements":' + JSON.stringify(status === "legacy" ? [] : [requirement]));
      await route.fulfill({ response, body: supplied });
    }
    await page.route("**/*", serveNotes);
    try {
      await search.fill("io.github.bystrovmaxim.notes");
      await card.getByText(current).waitFor({state:"hidden"});
      await check(expected, status === "legacy");
    } finally {
      await page.unroute("**/*", serveNotes);
      await search.fill("");
    }
    await card.getByText(current).waitFor();
  }
  await check(current, true);
}
