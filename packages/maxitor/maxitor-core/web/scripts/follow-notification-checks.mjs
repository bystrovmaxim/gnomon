import assert from "node:assert/strict";
import { setTimeout as delay } from "node:timers/promises";

/** Exercise the public wire contract from a real panel, including a pre-hook installation. */
export async function checkNotices(leader, viewer, follow, phone) {
  const viewport = leader.viewportSize();
  if (phone) await leader.setViewportSize({...viewport, width: 390});
  const stack = leader.getByRole("region", {name: "Notifications"});
  const statuses = stack.getByRole("status");
  const owner = new URL(leader.url()).pathname.split("/")[3];
  const sender = owner === "core" ? "Maxitor" : owner;
  const message = "Draft saved";
  const panel = leader.frameLocator("iframe.mx-panel-frame").first();
  const send = data => panel.locator("body").evaluate((_, data) => {
    for (const row of data) parent.postMessage({type: "panel.notify", ...row}, location.origin);
  }, data);
  await leader.evaluate(() => window.postMessage({type: "panel.notify", text: "Wrong window"}, location.origin));
  await send([{text: "Wrong owner", owner: "core"}, {text: " "}, {text: "bad", html: "<em>bad</em>"},
    {text: message + "."}, {text: " Draft   saved "}, {text: message}]);
  const plugin = statuses.filter({hasText: message});
  await plugin.waitFor({timeout: 4000});
  assert.equal(await plugin.textContent(), sender + " " + message);
  assert.equal(await statuses.count(), 2);
  assert(await follow.isVisible());
  const bounds = await stack.boundingBox();
  assert(bounds.x >= 0 && bounds.x + bounds.width <= leader.viewportSize().width);
  const close = stack.getByRole("button", {name: `Dismiss notification: ${sender} ${message}`, exact: true});
  await close.focus();
  await leader.keyboard.press("Enter");
  await plugin.waitFor({state: "hidden"});
  assert(await follow.isVisible());
  await send([{text: "<strong>Local only</strong>"}]);
  const literal = statuses.filter({hasText: "<strong>Local only</strong>"});
  await literal.waitFor({timeout: 4000});
  assert.equal(await literal.locator("strong").count(), 1, "Only the frame's title is markup");
  await delay(350);
  assert.equal(await viewer.getByText("Local only", {exact: false}).count(), 0);
  await stack.getByRole("button", {name: /Dismiss notification: .*Local only/}).click();
  assert.equal(await statuses.count(), 1);
  if (phone) await leader.setViewportSize(viewport);
  console.log("Notification ownership, deduplication, plain text, dismissal and tab isolation passed for", owner);
}
