// Keep the stand's real Notes offer and database untouched. For the legacy offer and two refusal cases,
// supply the same requirement records that the isolated installation checks get from the API.
// Plugins uses Next server actions. Scope the replacement to this page's Notes search and details.
import assert from "node:assert/strict";

export async function checkExtensionCards(page, admin) {
  const card = admin.locator(".mcard").filter({ has: admin.locator(".ptitle", { hasText: /^Notes/ }) });
  const install = { name: "Install", exact: true };
  const details = admin.locator(".plugin-profile");

  async function check(message, allowed) {
    const button = card.getByRole("button", install);
    // The text highlight changes immediately. Wait for the catalog request that decides availability.
    await button.and(admin.locator(allowed ? ":enabled" : ":disabled")).waitFor();
    assert.equal(await card.getByText(/^Requires /).count(), 0);
    assert.equal(await button.isEnabled(), allowed);
    await card.getByRole("button", { name: "Details" }).click();
    await details.waitFor();
    assert.equal(await details.getByText("Required extensions", { exact: true }).count(), message ? 1 : 0);
    if (message) await details.getByRole("group", { name: message, exact: true }).waitFor();
    assert.equal(await details.getByRole("button", install).count(), allowed ? 1 : 0);
    assert.equal(await details.locator("details").count(), 0);
    await details.getByText("SHA-256", { exact: true }).waitFor();
    assert.match(await details.locator(".plugin-digest").innerText(), /^[a-f0-9]{64}$/);
    await details.locator(".pf").getByRole("button", { name: "Close" }).click();
    await details.waitFor({ state: "hidden" });
  }

  const current = /^Requires events .+, installed [0-9]/;
  await check(current, true);
  const search = admin.getByLabel("Search plugins");
  const passport = "io.github.bystrovmaxim.notes";
  // A highlight appears before the debounced catalog request. Finish that request before switching fixtures.
  async function searchFor(value) {
    await Promise.all([
      page.waitForResponse(res => {
        const req = res.request();
        return !!req.headers()["next-action"] && req.postData()?.endsWith("," + JSON.stringify(value) + "]");
      }),
      search.fill(value),
    ]);
  }
  for (const [status, version, expected] of [
    ["legacy", null, null],
    ["extension_missing", null, "Requires probe >=1.0,<2, missing"],
    ["extension_range", "2.0.0", "Requires probe >=1.0,<2, installed 2.0.0"],
  ]) {
    const requirement = { extension: "probe", version: ">=1.0,<2", installed_version: version, status };
    async function serveNotes(route) {
      const req = route.request();
      if (!req.headers()["next-action"] || !req.postData()?.includes(passport)) return route.fallback();
      const response = await route.fetch();
      const body = await response.text();
      if (!body.includes(passport)) return route.fulfill({ response });
      const supplied = body.replace(/"extension_requirements":\[\{[^\]]*"extension":"events"[^\]]*\}\]/g,
        '"extension_requirements":' + JSON.stringify(status === "legacy" ? [] : [requirement]));
      await route.fulfill({ response, body: supplied });
    }
    await page.route("**/*", serveNotes);
    try {
      await searchFor(passport);
      await card.locator(".matched").waitFor();
      await check(expected, status === "legacy");
    } finally {
      await page.unroute("**/*", serveNotes);
      await searchFor("");
    }
    await card.locator(".matched").waitFor({state:"hidden"});
  }
  await check(current, true);
}
