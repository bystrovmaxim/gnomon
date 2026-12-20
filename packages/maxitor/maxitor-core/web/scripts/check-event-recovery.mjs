// A private mixed release on the disposable browser stand. Only the real worker can advance these queues.
import assert from "node:assert/strict";
import { randomUUID } from "node:crypto";
import { setTimeout as delay } from "node:timers/promises";
import { assertIcons } from "./audit-icons.mjs";
import { installMixed, resultCount, submitNote } from "./check-optional-events.mjs";
import { account, button, frame, installed, post, workspace } from "./check-optional-plugins.mjs";
import { fixtureControls } from "./optional-event-controls.mjs";

const notes = "io.github.bystrovmaxim.notes";
const skip = "Skip further delivery attempts";
const skipRoute = "/api/v1/plugins/events/skip";
const plugins = code => "/api/v1/organizations/" + code + "/plugins";
const statusRoute = code => plugins(code) + "/events/status";
const sheet = panel => panel.locator(".dlg.sheet");
const delivery = scope => scope.locator(".plugin-access").filter({ hasText: "Refresh status" });
const headers = ({ binding, revision = 0 }) => ({ "x-maxitor-tab": binding, "x-maxitor-tab-revision": String(revision) });
const target = (code, { subscriber, position, event_id }) => ({ code, subscriber, position, event_id });

function redacted(text, org) {
  assert(!text.includes(org.marker) && !org.items.some(id => text.includes(id)), "Private Notes data in recovery");
  assert(!/Bearer |Traceback|postgresql:|"(body|head|fields|token|item_id|optional_period_id)":/i.test(text),
    "Private delivery evidence or diagnostics in recovery");
}

async function read(org, path) {
  const response = await org.owner.request.get(path, { headers: org.headers });
  assert.equal(response.status(), 200, "Failed to inspect " + path);
  const data = await response.json();
  redacted(JSON.stringify(data), org);
  return data;
}

async function blockedRequest(org, context, tab, data, expected, path = skipRoute) {
  const response = await context.request.post(path, { headers: tab, data });
  assert.equal(response.status(), expected, "Unexpected response from " + path);
  const text = await response.text();
  redacted(text, org);
  assert(!text.includes("fact_id") && !text.includes("event_id"), "Denied response exposed a decision or position");
}

async function waitQueue(org, description, ready) {
  const end = Date.now() + 120_000;
  let head;
  do {
    const status = await read(org, statusRoute(org.code));
    assert(status.available, "Event delivery unavailable");
    head = status.queues.find(queue => queue.subscriber === org.observer.id);
    const outcomes = status.resolutions.filter(item => item.subscriber === org.observer.id);
    if (ready(head, outcomes)) return { head, outcomes };
    await delay(300);
  } while (Date.now() < end);
  const state = head ? [head.depth, head.position, head.attempts, head.in_flight].join("/") : "empty";
  throw new Error(description + " timed out (depth/position/attempts/in flight = " + state + ")");
}

async function drain(org, delivered, skipped) {
  const { outcomes } = await waitQueue(org, "Waiting for delivery " + delivered, (head, rows) =>
    !head && rows.some(row => row.writer === notes && row.delivered === delivered));
  const writer = outcomes.find(row => row.writer === org.writer.id);
  assert.equal(writer?.skipped ?? 0, skipped);
  assert.equal(writer?.delivered ?? 0, 0);
  assert(outcomes.every(row => !row.revoked && !row.ineligible), "Outage closed an access period");
  assert.equal(await resultCount(org, org.observer), delivered, "Receiver effect count");
  return outcomes.find(row => row.writer === notes);
}

async function preview(org, count) {
  const plan = await post(org.owner, "/api/v1/plugins/preview",
    { code: org.code, passport_id: notes, operation: "disable" }, org.headers);
  redacted(JSON.stringify(plan), org);
  const effects = plan.event_effects.filter(item => item.writer === notes && item.subscriber === org.observer.id);
  assert.equal(effects.length, 1);
  assert.equal(plan.pending_events, count);
  assert.equal(effects[0].affected, count);
  if (count) {
    assert.equal(plan.refusal, "pending_events");
    assert(!plan.review, "Blocked preview provided a confirmation");
  } else {
    assert(!plan.refusal && plan.review, "Missing fresh confirmation for drained queue");
  }
  return plan;
}

async function rules(org, enabled) {
  const details = await read(org, plugins(org.code) + "/" + org.observer.id);
  const incoming = details.event_access.subscriptions;
  assert(incoming.some(rule => rule.writer === org.writer.id && !rule.optional && rule.status === "active"));
  const optional = incoming.filter(rule => rule.writer === notes);
  assert.equal(optional.length, 2);
  assert(optional.every(rule => rule.optional && rule.status === (enabled ? "active" : "inactive")));
  const starts = optional.flatMap(rule => Object.values(rule.starts));
  assert.equal(starts.length, enabled ? 2 : 0);
  return starts;
}

async function details(org, panel, title, count) {
  await button(installed(panel, title), title).press("Enter");
  const dialog = panel.locator(".plugin-profile");
  const label = count ? org.observer.title + " · " + count + " pending" : "No pending deliveries";
  await delivery(dialog).getByText(label, { exact: true }).waitFor();
  redacted(await dialog.innerText(), org);
  return dialog;
}

async function checkBlocked(org, count, head) {
  const dialog = sheet(org.panel);
  const alert = dialog.locator(".plugin-effects [role=alert]");
  await alert.filter({ hasText: count + " pending " }).waitFor();
  await dialog.getByText("Notes → " + org.observer.title, { exact: true }).waitFor();
  await delivery(dialog).getByText(head.event_id, { exact: true }).waitFor();
  await button(dialog, "Review again").waitFor();
  assert.equal(await button(dialog, "Disable").count(), 0);
  redacted(await dialog.innerText(), org);
  await assertIcons(org.admin);
}

async function denied(org, deputy, head) {
  const { code, member, owner, admin, panel } = org;
  const item = target(code, head);
  const outsider = "other-" + code;
  await post(member, "/api/v1/organizations", { name: outsider, code: outsider });
  const bind = async code => headers(await post(member, "/api/v1/presence/bind", { code }));
  const memberStatus = await member.request.get(statusRoute(code));
  assert.equal(memberStatus.status(), 404);
  redacted(await memberStatus.text(), org);
  await blockedRequest(org, member, await bind(code), item, 404);
  await blockedRequest(org, member, await bind(outsider), { ...item, code: outsider }, 409);
  await blockedRequest(org, owner, org.headers, { ...item, position: head.position + 1 }, 409);

  // Follow the leader's actual settings panel. Use the same bound tab to try a server-side write.
  const follower = await deputy.newPage();
  await follower.addInitScript(() => {
    addEventListener("message", event => {
      if (event.origin === location.origin && event.source === parent && event.data?.type === "panel.tab") {
        window.checkedTab = event.data.context;
      }
    });
  });
  await follower.goto(org.root + "/core/settings/plugins");
  const name = (await admin.locator(".mx-avatar").getAttribute("title")).split("\n")[0];
  await button(follower, "View " + name).click();
  await button(follower.getByRole("group", { name, exact: true }), "Follow").click();
  await follower.locator(".mx-follow-status").waitFor();
  const leader = await details(org, panel, org.observer.title, 4);
  const copy = frame(follower).locator(".plugin-profile[inert]");
  await copy.getByText("This tab is read-only.", { exact: true }).waitFor();
  await copy.getByText(head.event_id, { exact: true }).waitFor();
  assert.equal(await copy.locator("button").filter({ hasText: skip }).count(), 0);
  const tab = await copy.evaluate(element => element.ownerDocument.defaultView.checkedTab);
  assert(tab?.readOnly && tab.binding && Number.isInteger(tab.revision));
  await blockedRequest(org, deputy, headers(tab), item, 403);
  await button(follower, "Stop").click();
  await button(follower.getByRole("dialog", { name: "Stop following?" }), "Stop following").click();
  await follower.locator(".mx-follow-status").waitFor({ state: "hidden" });
  // Follow notifications persist until the owner dismisses them. They can overlap the panel footer.
  const dismiss = admin.getByRole("button", { name: /^Dismiss notification:/ });
  while (await dismiss.count()) await dismiss.first().click();
  await button(leader, "Close").press("Enter");
  await leader.waitFor({ state: "hidden" });
  return follower;
}

async function skipFailed(org, head) {
  const dialog = sheet(org.panel);
  const queue = delivery(dialog);
  await queue.getByText("Notes deliveries are waiting behind an event from " + org.writer.title + ".",
    { exact: false }).waitFor();
  const group = queue.getByRole("group", { name: skip });
  await button(queue, skip).press("Enter");
  await group.getByText(/An attempt already sent may still finish/).waitFor();
  const cancel = button(group, "Cancel");
  assert(await cancel.evaluate(el => el === el.ownerDocument.activeElement), "Skip must focus Cancel");
  await cancel.press("Enter");
  await group.waitFor({ state: "hidden" });
  const current = await read(org, statusRoute(org.code));
  assert(current.queues.some(row => row.event_id === head.event_id && row.depth === 4 && row.can_skip));
  await button(queue, skip).press("Enter");
  await button(group, skip).press("Enter");
  await queue.getByText("Further delivery attempts have stopped for this event.", { exact: true }).waitFor();
  const repeat = () => post(org.owner, skipRoute, target(org.code, head), org.headers);
  const first = await repeat();
  assert(first.stopped && first.fact_id && first.fact_id === (await repeat()).fact_id, "Skip repeated a decision");
  const { head: next, outcomes } = await waitQueue(org, "Next optional position",
    row => row?.depth === 3 && row.writer === notes && row.position === head.position + 1);
  assert.equal(outcomes.find(item => item.writer === org.writer.id)?.skipped, 1);
  await button(dialog, "Review again").press("Enter");
  await checkBlocked(org, 3, next);
  await preview(org, 3);
  return next;
}

async function restartBlocked(org, second, receiver, head) {
  await second.setViewportSize({ width: 375, height: 812 });
  await second.goto(org.root + "/core/settings/plugins");
  const observer = await details(org, frame(second), org.observer.title, 3);
  await observer.getByText(head.event_id, { exact: true }).waitFor();
  assert(await observer.locator(".plugin-overview").evaluate(el => el.scrollWidth <= el.clientWidth + 1),
    "Recovery details overflow on mobile");
  await assertIcons(second);
  await receiver.restart();
  await drain(org, 4, 1);
  await button(delivery(observer), "Refresh status").press("Enter");
  await observer.getByText("No pending deliveries", { exact: true }).waitFor();
  await observer.locator('[aria-label="Delivered 0 · Skipped 1 · Access revoked 0 · Access period ended 0"]').waitFor();
  await observer.locator('[aria-label="Delivered 4 · Skipped 0 · Access revoked 0 · Access period ended 0"]').waitFor();
  assert.equal((await read(org, plugins(org.code) + "/" + notes)).state, "enabled");
  await button(sheet(org.panel), "Review again").press("Enter");
  await button(sheet(org.panel), "Disable").waitFor();
  const tab = await observer.evaluate(element => element.ownerDocument.defaultView.checkedTab);
  assert(tab?.readOnly === false && tab.binding && Number.isInteger(tab.revision));
  return { owner: second.context(), code: org.code, headers: headers(tab) };
}

async function staleReview(org, actor, receiver, initial) {
  const { code, panel, owner } = org;
  const old = await preview(org, 0);
  const data = { code, passport_id: notes, review: old.review };
  await receiver.hold();
  org.items.push(await submitNote(actor, org.marker + " new"));
  await receiver.entered();
  const { head } = await waitQueue(org, "Outstanding new arrival", row => row?.depth === 1 && row.in_flight);
  assert(!head.can_skip, "Initial in-flight request offered a skip");
  await blockedRequest(org, owner, org.headers, target(code, head), 409);
  const plan = await preview(org, 1);
  assert.equal(plan.event_effects.find(effect => effect.subscriber === org.observer.id && effect.writer === notes).in_flight, 1);
  const dialog = sheet(panel);
  await button(dialog, "Disable").press("Enter");
  await dialog.getByText(/The queue or access changed since this review/).waitFor();
  await button(dialog, "Review again").press("Enter");
  await checkBlocked(org, 1, head);
  assert.equal(await button(dialog, skip).count(), 0);
  await receiver.recover();
  await drain(org, 5, 1);
  await blockedRequest(org, owner, org.headers, data, 409, "/api/v1/plugins/disable");
  assert.deepEqual(await rules(org, true), initial);
  await button(dialog, "Review again").press("Enter");
  await button(dialog, "Disable").press("Enter");
  await button(installed(panel, "Notes"), "Enable").waitFor();
  await rules(org, false);
  await button(installed(panel, "Notes"), "Enable").press("Enter");
  await button(dialog, "Enable").press("Enter");
  await button(installed(panel, "Notes"), "Disable").waitFor();
  const resumed = await rules(org, true);
  assert(resumed.every(value => initial.every(old => Date.parse(value) > Date.parse(old))),
    "Restoring Notes reused a closed coverage period");
  org.items.push(await submitNote(org, org.marker + " resumed"));
  await drain(org, 6, 1);
}

export async function checkEventRecovery(browser, base, codeFor, releases) {
  const url = new URL(base);
  assert.equal(url.hostname, "localhost");
  const options = { baseURL: base, extraHTTPHeaders: { Origin: url.origin }, viewport: { width: 1366, height: 925 } };
  const owner = await browser.newContext(options);
  const member = await browser.newContext(options);
  const deputy = await browser.newContext(options);
  try {
    for (const context of [owner, member, deputy]) {
      context.setDefaultTimeout(20_000);
      await context.addInitScript(() => localStorage.setItem("maxitor_cookie_consent", "1"));
    }
    const run = Date.now().toString(36);
    await account(owner, "leader-" + run, codeFor);
    const email = await account(member, "member-" + run, codeFor);
    const org = await workspace(owner, member, email, "r-" + run);
    const other = await account(deputy, "deputy-" + run, codeFor);
    const { invitation } = await post(owner, "/api/v1/organizations/invitations",
      { code: org.code, email: other, is_admin: true }, org.headers);
    await post(deputy, "/api/v1/invitations/accept", { invitation_id: invitation.id });
    Object.assign(org, await installMixed(org, releases), { marker: "private-" + randomUUID(), items: [] });
    const starts = await rules(org, true);
    org.items.push(await submitNote(org, org.marker + " baseline"));
    const { organization } = await drain(org, 1, 0);
    const receiver = fixtureControls({ ...org.observer, organization });
    const writer = fixtureControls({ ...org.writer, organization });
    try {
      await receiver.fail();
      await writer.emit();
      await waitQueue(org, "Failed required writer", row => row?.writer === org.writer.id && row.can_skip);
      for (let index = 0; index < 3; index++) org.items.push(await submitNote(org, org.marker + " " + index));
      const { head } = await waitQueue(org, "Three Notes behind the required writer",
        row => row?.depth === 4 && row.writer === org.writer.id && row.can_skip);
      await preview(org, 3);
      console.log("OK   Queue depth four, three affected Notes positions and no disable proof");
      const second = await denied(org, deputy, head);
      console.log("OK   Member, other organization and read-only follower cannot skip");
      const provider = await details(org, org.panel, "Notes", 4);
      await button(provider, "Disable").press("Enter");
      await checkBlocked(org, 3, head);
      const next = await skipFailed(org, head);
      console.log("OK   One confirmed skip, repeated without a new decision");
      const actor = await restartBlocked(org, second, receiver, next);
      console.log("OK   Receiver restarted, three deliveries recovered and provider still enabled");
      await staleReview(org, actor, receiver, starts);
      console.log("OK   Mixed queue 4/3, read-only and tenant denials, one skip, restart, stale review and 6 effects");
    } finally {
      await receiver.recover();
    }
  } finally {
    await Promise.all([deputy.close(), member.close(), owner.close()]);
  }
}
