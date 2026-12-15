// Keep the stand's real Notes offer and database untouched. For the two refusal cases,
// supply the same requirement records that the isolated installation checks get from the API.
// Plugins uses Next server actions. Scope the replacement to this page's Notes search and details.
import assert from "node:assert/strict";

export async function checkExtensionCards(page, admin) {
  const card = admin.locator(".mcard").filter({ has: admin.locator(".ptitle", { hasText: /^Notes/ }) });
  const install = { name: "Install", exact: true };
  const details = admin.locator(".panel").filter({ hasText: "From its passport" });

  async function check(message) {
    const button = card.getByRole("button", install);
    await button.waitFor();
    if (message) await card.getByText(message, { exact: true }).waitFor();
    else assert.equal(await card.getByText(/^Requires /).count(), 0);
    assert.equal(await button.isEnabled(), !message);
    await card.getByRole("button", { name: "Details" }).click();
    await details.waitFor();
    assert.equal(await details.getByText("Core extensions", { exact: true }).count(), message ? 1 : 0);
    if (message) await details.getByText(message, { exact: true }).waitFor();
    assert.equal(await details.getByRole("button", install).count(), message ? 0 : 1);
    await details.locator(".pf").getByRole("button", { name: "Close" }).click();
    await details.waitFor({ state: "hidden" });
  }

  await check(null);
  const search = admin.getByLabel("Search plugins");
  for (const [status, version, expected] of [
    ["extension_missing", null, "Requires probe >=1.0,<2, missing"],
    ["extension_range", "2.0.0", "Requires probe >=1.0,<2, installed 2.0.0"],
  ]) {
    const requirement = { extension: "probe", version: ">=1.0,<2", installed_version: version, status };
    async function serveNotes(route) {
      if (!route.request().headers()["next-action"]) return route.fallback();
      const response = await route.fetch();
      const body = await response.text();
      if (!body.includes("io.github.bystrovmaxim.notes")) return route.fulfill({ response });
      const supplied = body.replaceAll('"extension_requirements":[]', '"extension_requirements":' + JSON.stringify([requirement]));
      await route.fulfill({ response, body: supplied });
    }
    await page.route("**/*", serveNotes);
    try {
      await search.fill("io.github.bystrovmaxim.notes");
      await check(expected);
    } finally {
      await page.unroute("**/*", serveNotes);
      await search.fill("");
    }
    await card.getByText(expected, { exact: true }).waitFor({ state: "hidden" });
  }
  await check(null);
}
