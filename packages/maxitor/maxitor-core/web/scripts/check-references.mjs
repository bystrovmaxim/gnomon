// Protected links through installed plugin panels, real member tabs and the local operator review.
import assert from "node:assert/strict";
import { mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { setTimeout as delay } from "node:timers/promises";

import { assertIcons } from "./audit-icons.mjs";
import { install, upload } from "./check-optional-events.mjs";
import { button, frame, installed, post, waitForRunner } from "./check-optional-plugins.mjs";
import { interruptReservation, organization, referencesStand, setup, trackPrivateRelease, waitForRelease } from "./reference-browser-stand.mjs";

export { referencesStand };

const notes = { title: "Notes", shortName: "notes", id: "io.github.bystrovmaxim.notes" };
const brief = "Review brief", project = "Project brief", support = "Support plan";
const api = (org, plugin = notes) => `/p/${plugin.shortName}/api/${org.code}`;
const editorURL = (org, plugin) => org.root + "/" + plugin.shortName + "/items";
const noteURL = (org, note) => org.root + "/notes/items/" + note.item;
const blockerURL = target => "/api/v1/plugins/references/blockers?target_locator=" + encodeURIComponent(target);
const details = org => `/api/v1/organizations/${org.code}/plugins/${notes.id}`;
const section = (page, label) => frame(page).locator(".ref-slot").filter({ hasText: label });

async function read(context, path) {
  const response = await context.request.get(path);
  assert.equal(response.status(), 200, "A current authorized read failed");
  return response.json();
}

async function until(message, check) {
  const end = Date.now() + 30_000;
  do {
    if (await check()) return;
    await delay(250);
  } while (Date.now() < end);
  throw new Error(message);
}

async function evidence(org, page, name) {
  await assertIcons(page);
  assert(await frame(page).locator("body").evaluate(el => el.scrollWidth <= el.clientWidth + 1), name + " overflowed");
  await page.screenshot({ path: join(org.evidence, org.size + "-" + name + ".png") });
}

// Installation notices stay on the shell until the user dismisses them. On a phone they cover the next dialog.
async function dismissNotices(page) {
  const dismiss = page.getByRole("button", { name: /^Dismiss notification:/ });
  for (const notice of (await dismiss.all()).reverse()) await notice.press("Enter");
}

async function ready(org, plugin) {
  await Promise.all([
    waitForRunner(org.owner, api(org, plugin) + (plugin === notes ? "/lists/list_items" : "/items")),
    waitForRunner(org.owner, `/p/${plugin.shortName}/${org.code}` + (plugin === notes ? "" : "/items")),
  ]);
}

async function addPrivate(org, release) {
  await dismissNotices(org.admin);
  await upload(org, release, true);
  await install(org, release);
  await ready(org, release);
}

async function activate(org, plugin, enabled) {
  await dismissNotices(org.admin);
  const row = installed(org.panel, plugin.title);
  const verb = enabled ? "Enable" : "Disable";
  await button(row, verb).click();
  await button(org.panel.locator(".ft"), verb).click();
  await button(row, enabled ? "Disable" : "Enable").waitFor();
  if (enabled) await ready(org, plugin);
}

async function editor(org, page, plugin) {
  await page.goto(editorURL(org, plugin));
  await page.locator("iframe.mx-panel-frame:not(.waiting)").waitFor();
  await frame(page).locator(".ref-editor h1").waitFor();
  await frame(page).getByRole("textbox", { name: "Description", exact: true }).waitFor();
}

async function addNote(org, title, body) {
  const base = api(org);
  const { item_id: item } = await post(org.owner, base + "/items", { title }, org.headers);
  await post(org.owner, base + "/notes", { item_id: item, body }, org.headers);
  const result = await post(org.owner, base + "/revisions", { item_id: item, title, comment: "Initial publication" }, org.headers);
  assert.equal(result.number, 1);
  const { notes: [published] } = await read(org.owner, base + "/items/" + item + "/published");
  assert.equal(published.body, body);
  return { item, title, id: published.id, body };
}

async function select(page, label, title, { replace = false, task = false, lost = false, stale = false } = {}) {
  const kind = task ? "task" : "note";
  const picker = frame(page).getByRole("dialog", { name: (replace ? "Replace " : "Link ") + kind });
  const opener = button(section(page, label), (replace ? "Replace" : "Link " + kind) + " · " + label);
  await opener.press("Enter");
  const field = picker.getByLabel("Search available " + kind + "s");
  await until("The picker did not focus search", () => field.evaluate(el => el.ownerDocument.activeElement === el));
  await field.fill(title);
  const choice = picker.locator(".ref-option").filter({ hasText: title });
  const saved = page.waitForResponse(response =>
    response.request().method() === "POST" && response.url().endsWith("/references/" + (replace ? "replace" : "attach")));
  await choice.press("Enter");
  if (replace) await button(frame(page).getByRole("dialog"), "Replace link").press("Enter");
  const response = await saved;
  assert.equal(response.status(), lost ? 502 : stale ? 409 : 200);
  if (lost) return response.request().postDataJSON().operation_id;
  if (!stale) {
    assert.equal((await response.json()).outcome, "saved");
    await button(section(page, label), title).waitFor();
  }
}

async function remove(org, page, plugin, label) {
  const row = section(page, label);
  await button(row, "Remove · " + label).press("Enter");
  const dialog = frame(page).getByRole("dialog", { name: "Remove link?" });
  const detached = page.waitForResponse(response =>
    response.request().method() === "POST" && new URL(response.url()).pathname === api(org, plugin) + "/references/detach");
  await button(dialog, "Remove link").press("Enter");
  const response = await detached;
  assert.equal(response.status(), 200);
  const change = await response.json();
  assert.equal(change.operation_id, response.request().postDataJSON().operation_id);
  assert.equal(change.outcome, "saved");
  await row.getByText(/^No (note|task) linked$/).waitFor();
  await waitForRelease(org, plugin, change);
}

async function noteAction(page, note, action) {
  await page.locator("iframe.mx-panel-frame:not(.waiting)").waitFor();
  const card = frame(page).locator(`.nt-card[data-room-anchor="note:${note.id}"]`);
  await card.waitFor();
  if (await button(card, "Note actions").isVisible()) {
    await button(card, "Note actions").click();
    await button(frame(page).getByRole("dialog"), action + " in my draft").click();
  } else await button(card, action).press("Enter");
}

async function publication(page, title, comment) {
  const panel = frame(page);
  await button(panel, "Publish").click();
  await panel.getByLabel("Title", { exact: true }).fill(title);
  await panel.getByRole("textbox", { name: "Comment", exact: true }).fill(comment);
}

async function revise(org, page, note) {
  await page.goto(noteURL(org, note) + "/published");
  await noteAction(page, note, "Edit");
  const body = "Confirm the support owner with Leo before rollout.";
  const panel = frame(page);
  await panel.getByLabel("The note's text").fill(body);
  await button(panel, "Save").click();
  await panel.locator(".nt-edit").waitFor({ state: "detached" });
  await publication(page, "Review update", "Change the published text without moving either link");
  await button(panel, "Publish v2").click();
  await page.waitForURL(/\/published$/);
  await panel.locator(".nt-body", { hasText: body }).waitFor();
  return { ...note, body };
}

async function destination(org, page, plugin, label, note) {
  await editor(org, page, plugin);
  await button(section(page, label), note.title).press("Enter");
  await page.waitForURL(url => url.pathname === noteURL(org, note) + "/published" &&
    !url.searchParams.has("at") && url.searchParams.get("note") === note.id);
  const card = frame(page).locator(`.nt-card.fresh[data-room-anchor="note:${note.id}"]`);
  await card.locator(".nt-body", { hasText: note.body }).waitFor();
  await until("Published did not focus the saved note", () => card.evaluate(el => el.ownerDocument.activeElement === el));
  await evidence(org, page, "opened-from-" + plugin.title);
}

async function submitRevision(org, page, label, rollback) {
  const request = page.waitForResponse(reply =>
    reply.request().method() === "POST" && reply.url().endsWith(api(org) + (rollback ? "/revisions/rollback" : "/revisions")));
  await button(frame(page).getByRole("dialog"), label).press("Enter");
  return request;
}

async function refused(org, page, label, rollback = false) {
  const response = await submitRevision(org, page, label, rollback);
  assert.equal(response.status(), 409);
  const body = await response.json();
  assert.deepEqual(Object.keys(body).sort(), ["error", "message", "target_locator"]);
  assert.equal(body.error, "reference_in_use");
  assert.equal(body.message, "This note is still in use.");
  assert(typeof body.target_locator === "string" && !!body.target_locator);
  const notice = frame(page).locator(".nt-reference-notice.warn");
  await notice.waitFor();
  assert.match(await notice.innerText(), rollback ? /current revision and your draft are unchanged/ : /All changes are still in your draft/);
  return body.target_locator;
}

async function inspection(org, page, target, available) {
  const panel = frame(page);
  const reply = page.waitForResponse(r => new URL(r.url()).pathname.endsWith("/references/blockers"));
  await button(panel, "View links").press("Enter");
  const response = await reply;
  assert.equal(response.status(), 200);
  assert.equal(new URL(response.url()).searchParams.get("target_locator"), target);
  const visible = available ? [{ plugin: "Tasks", title: "Prepare the launch review" }] : [];
  assert.deepEqual(await response.json(), { visible });
  const details = panel.getByRole("dialog", { name: "Where this note is used" });
  if (available) await details.locator(".nt-references li").waitFor();
  else await details.getByText(/Link details are unavailable/).waitFor();
  assert.equal(await details.locator("li").count(), visible.length);
  assert.doesNotMatch(await details.innerText(), /Projects|December launch|hidden|\d+ (?:links|sources)/i);
  await evidence(org, page, available ? "restricted" : "unavailable");
  await button(details, "Back to draft").press("Enter");
  await until("Restored dialog did not focus View links",
    () => button(panel, "View links").evaluate(el => el.ownerDocument.activeElement === el));
}

async function protectedPublication(org, ownerPage, reader, note) {
  const { tasks, projects } = org.releases;
  const path = noteURL(org, note);
  await reader.goto(path + "/published");
  await noteAction(reader, note, "Delete");
  await frame(reader).getByText("In your draft: deleted", { exact: true }).click();
  await frame(reader).locator(".nt-kind", { hasText: "Deleted" }).waitFor();
  const reason = "Preserve this comment while the links are reviewed.";
  await publication(reader, "Retire checklist", reason);
  const first = await refused(org, reader, "Publish v3");
  await inspection(org, reader, first, true);
  const all = await read(org.owner, blockerURL(first));
  assert.deepEqual(all.visible.map(s => s.plugin).sort(), ["Projects", "Tasks"]);
  await editor(org, ownerPage, tasks);
  await remove(org, ownerPage, tasks, brief);
  await until("Task link not released", async () => (await read(org.owner, blockerURL(first))).visible.length === 1);
  const second = await refused(org, reader, "Try again");
  await inspection(org, reader, second, false);
  const projectsStopped = await trackPrivateRelease(org, projects);
  await activate(org, projects, false);
  await until("The disabled Projects release still has containers", projectsStopped);
  await refused(org, reader, "Try again");
  assert.equal(await frame(reader).getByRole("textbox", { name: "Comment", exact: true }).inputValue(), reason);
  const before = await read(org.owner, api(org) + "/items/" + note.item + "/published");
  assert.equal(before.notes[0].body, note.body);
  assert.equal(before.revision.number, 2);
  await activate(org, projects, true);
  await editor(org, ownerPage, projects);
  const stale = await org.owner.newPage();
  await editor(org, stale, projects);
  await button(section(stale, project), note.title).waitFor();
  await remove(org, ownerPage, projects, project);
  await until("Project link not released", async () => !(await read(org.owner, blockerURL(second))).visible.length);
  assert.equal((await submitRevision(org, reader, "Try again", false)).status(), 200);
  await reader.waitForURL(url => url.pathname === path + "/published");
  const after = await read(org.owner, api(org) + "/items/" + note.item + "/published");
  assert.equal(after.notes.length, 0);
  assert.equal(after.revision.number, 3);
  await post(org.owner, api(org) + "/revisions/rollback", {
    item_id: note.item, to_revision: 2, title: "Reopen the checklist", comment: "The previous lifetime must remain closed",
  }, org.headers);
  const reopened = await read(org.owner, api(org) + "/items/" + note.item + "/published");
  assert.equal(reopened.notes[0].id, note.id);
  await button(section(stale, project), note.title).click();
  await frame(stale).getByText("This note is unavailable", { exact: true }).waitFor();
  assert.equal(new URL(stale.url()).pathname, editorURL(org, projects));
  await stale.close();
}

async function calendar(org, page) {
  const before = await read(org.owner, details(org));
  const { calendar } = org.releases;
  await addPrivate(org, calendar);
  const after = await read(org.owner, details(org));
  assert(before.reference_installation && before.reference_installation === after.reference_installation);
  assert.equal(before.sha256, after.sha256);
  const other = await addNote(org, "Review agenda", "Open the support discussion at 10:00.");
  await editor(org, page, calendar);
  await select(page, "Supporting note", other.title);
  await select(page, "Related task", "Prepare the launch review", { task: true });
  await evidence(org, page, "calendar");
  await button(section(page, "Related task"), "Prepare the launch review").press("Enter");
  await page.waitForURL(url => url.pathname === editorURL(org, org.releases.tasks) && url.searchParams.get("task") === "42");
  await frame(page).getByRole("heading", { name: "Prepare the launch review" }).waitFor();
  await editor(org, page, calendar);
  await remove(org, page, calendar, "Related task");
  await remove(org, page, calendar, "Supporting note");
}

async function follow(org, leader, reader) {
  const { tasks } = org.releases;
  const taskRead = () => reader.waitForResponse(response =>
    response.request().method() === "GET" && new URL(response.url()).pathname === api(org, tasks) + "/items");
  await editor(org, leader, tasks);
  const initial = taskRead();
  await editor(org, reader, tasks);
  const revision = Number((await initial).request().headers()["x-maxitor-tab-revision"]);
  // The administrator also has Settings open. Select this tab as the active one before following it.
  await leader.bringToFront();
  await frame(leader).locator(".ref-editor h1").click();
  await reader.bringToFront();
  const person = button(reader, "View Anna Morozova");
  if (org.phone) {
    const more = button(reader, "More people on this page");
    await person.or(more).first().waitFor();
    if (await person.isVisible()) await person.click();
    else {
      await more.click();
      await reader.getByRole("group", { name: "People on this page" }).getByRole("button", { name: /Anna Morozova/ }).click();
    }
  } else await person.click();
  const refresh = taskRead();
  await button(reader.getByRole("group", { name: "Anna Morozova", exact: true }), "Follow").click();
  const response = await refresh;
  assert.equal(response.status(), 200, "Follow must keep the task readable");
  assert(Number(response.request().headers()["x-maxitor-tab-revision"]) > revision, "Follow read used the previous tab revision");
  const panel = frame(reader);
  await panel.getByRole("heading", { name: "Prepare the launch review" }).waitFor();
  await panel.getByText("Read only", { exact: true }).waitFor();
  assert(await button(panel, "Save description").isDisabled());
  assert(await button(panel, "Link note · " + support).isDisabled());
  assert(!await panel.getByRole("textbox", { name: "Description", exact: true }).isEditable());
  await evidence(org, reader, "following");
  await button(reader, org.phone ? "Following Anna Morozova · actions" : "Stop").click();
  if (org.phone) await button(reader.getByRole("dialog", { name: "Following Anna Morozova" }), "Stop following").click();
  await button(reader, "Stop following").click();
  await panel.getByText("Link changes save separately.", { exact: true }).waitFor();
}

async function staleEditor(org, ownerPage, reader) {
  const one = await addNote(org, "Support rota", "Leo covers the morning.");
  const two = await addNote(org, "After-hours rota", "Anna covers the evening.");
  const replacement = await addNote(org, "Emergency rota", "Escalate to the on-call team.");
  await editor(org, ownerPage, org.releases.tasks);
  await select(ownerPage, support, one.title);
  await editor(org, reader, org.releases.tasks);
  await button(section(reader, support), one.title).waitFor();
  const draft = "Check this plan with Leo before the review.";
  await frame(reader).getByRole("textbox", { name: "Description", exact: true }).fill(draft);
  await select(ownerPage, support, two.title, { replace: true });
  await select(reader, support, replacement.title, { replace: true, stale: true });
  await button(frame(reader), "Review current link").waitFor();
  assert.equal(await frame(reader).getByRole("textbox", { name: "Description", exact: true }).inputValue(), draft);
  await button(section(reader, support), two.title).waitFor();
  await evidence(org, reader, "stale");
  await button(frame(reader), "Review current link").click();
  await button(frame(reader), "Save description").click();
  await frame(reader).getByText("Description saved").waitFor();
  await editor(org, ownerPage, org.releases.tasks);
  assert.equal(await frame(ownerPage).getByRole("textbox", { name: "Description", exact: true }).inputValue(), draft);
  await remove(org, ownerPage, org.releases.tasks, support);
}

async function rollback(org, page, operator) {
  const first = await addNote(org, "Runbook", "Original runbook.");
  const base = api(org);
  const drop = await org.owner.request.delete(base + "/notes/" + first.id + "?item_id=" + first.item + "&base_revision=1", { headers: org.headers });
  assert.equal(drop.status(), 200);
  await post(org.owner, base + "/notes", { item_id: first.item, body: "Updated runbook." }, org.headers);
  await post(org.owner, base + "/revisions", { item_id: first.item, title: "Replace runbook", comment: "Second revision" }, org.headers);
  await editor(org, operator, org.releases.tasks);
  await select(operator, brief, first.title);
  await page.goto(noteURL(org, first) + "/published");
  await frame(page).getByText("Updated runbook.", { exact: true }).waitFor();
  for (let index = 0; index < 2; index++) {
    const previous = page.url();
    await button(page, "The previous change").click();
    await page.waitForURL(url => url.href !== previous && url.searchParams.has("at"));
  }
  await button(frame(page), "Roll back to v1").click();
  const reason = "Restore the original runbook.";
  await frame(page).getByRole("textbox", { name: "Comment", exact: true }).fill(reason);
  const target = await refused(org, page, "Roll back to v1", true);
  await evidence(org, page, "rollback");
  await remove(org, operator, org.releases.tasks, brief);
  await until("Rollback link not released", async () => !(await read(org.owner, blockerURL(target))).visible.length);
  assert.equal(await frame(page).getByRole("textbox", { name: "Comment", exact: true }).inputValue(), reason);
  assert.equal((await submitRevision(org, page, "Try again", true)).status(), 200);
  await page.waitForURL(url => !url.searchParams.has("at"));
  await frame(page).getByText(first.body, { exact: true }).waitFor();
}

async function intervention(org, page) {
  const target = await addNote(org, "Interrupted attachment", "Only an abandoned reservation can be repaired.");
  await editor(org, page, org.releases.tasks);
  await interruptReservation(org, async waitForExhaustion => {
    const operation = await select(page, brief, target.title, { lost: true });
    await waitForExhaustion(operation);
    await dismissNotices(org.admin);
    const panel = org.panel;
    await button(installed(panel, "Notes"), "Details").press("Enter");
    await button(panel, "Inspect operations").press("Enter");
    const review = panel.locator(".reference-recovery");
    await button(review, "Retry").press("Enter");
    await button(review, "Schedule retry").press("Enter");
    await review.getByText(/will retry the confirmation/).waitFor();
    await button(review, "Done").click();
    await button(panel, "Inspect operations").click();
    await button(review, "Verify cancellation").press("Enter");
    await button(review, "Verify").press("Enter");
    const confirm = button(review, "Release reservation");
    const reason = review.getByLabel("Reason for repair");
    await reason.waitFor();
    assert(await confirm.isDisabled(), "Repair without a reason");
    const why = "The task cancelled this exact save before committing the replacement.";
    await reason.fill(why);
    await evidence(org, org.admin, "review");
    await confirm.press("Enter");
    await review.getByRole("heading", { name: "Audit record" }).waitFor();
    await review.getByText(why, { exact: true }).waitFor();
    await evidence(org, org.admin, "repair");
    await button(review, "Done").click();
    await review.getByText("No pending operations").waitFor();
  });
}

async function revoke(org, page, reader) {
  const target = await addNote(org, "Private support work", "Only a current member may see this text.");
  await editor(org, page, org.releases.tasks);
  await select(page, brief, target.title);
  await editor(org, reader, org.releases.tasks);
  await button(section(reader, brief), target.title).waitFor();
  const tasks = api(org, org.releases.tasks);
  const { items: [task] } = await read(org.member, tasks + "/items");
  const { relation, slot } = task.slots[0];
  const body = { source: task.source, relation, slot };
  const { binding } = await post(org.member, "/api/v1/presence/bind", { code: org.code });
  const headers = { "x-maxitor-tab": binding, "x-maxitor-tab-revision": "0" };
  const verified = await post(org.member, tasks + "/references/open", body, headers);
  assert.equal(verified.panel.query.note, target.id);
  const base = api(org);
  const drop = await org.owner.request.delete(base + "/notes/" + target.id + "?item_id=" + target.item + "&base_revision=1", { headers: org.headers });
  assert.equal(drop.status(), 200);
  const refused = await org.owner.request.post(base + "/revisions", {
    headers: org.headers, data: { item_id: target.item, title: "Revoked access", comment: "Keep the active protection" },
  });
  assert.equal(refused.status(), 409);
  const current = blockerURL((await refused.json()).target_locator);
  assert.equal((await read(org.member, current)).visible.length, 1);
  const { users } = await read(org.owner, `/api/v1/organizations/${org.code}/users`);
  const member = users.find(row => row.email === org.email);
  assert(member && !member.is_admin);
  const { user } = await post(org.owner, "/api/v1/organizations/users/block", { code: org.code, user_id: member.id }, org.headers);
  assert.equal(user.state, "blocked");
  for (const response of [
    await org.member.request.post(tasks + "/references/open", { data: body, headers }),
    await org.member.request.get(base + "/items/" + target.item + "/published"),
    await org.member.request.get(current),
  ]) {
    assert([401, 403, 404].includes(response.status()));
    const text = await response.text();
    assert(!text.includes(target.body) && !text.includes(target.title));
    assert.doesNotMatch(text, /"(?:visible|count|sources|target_locator)"\s*:/);
  }
  await reader.goto(noteURL(org, target) + "/published?note=" + target.id);
  await reader.getByText("No such organization").waitFor();
  assert.equal(await reader.locator("iframe.mx-panel-frame").count(), 0);
}

async function journey(org) {
  const owner = await org.owner.newPage();
  const reader = await org.member.newPage();
  const { tasks, projects } = org.releases;
  await addPrivate(org, tasks);
  await editor(org, owner, tasks);
  await button(section(owner, brief), "Link note · " + brief).press("Enter");
  await frame(owner).getByText("No matching notes.").waitFor();
  await owner.keyboard.press("Escape");
  await dismissNotices(org.admin);
  await install(org, notes);
  await ready(org, notes);
  await addPrivate(org, projects);
  const original = await addNote(org, "Launch checklist", "Confirm the rollout owner.");
  await editor(org, owner, tasks);
  await select(owner, brief, original.title);
  await evidence(org, owner, "tasks");
  await editor(org, owner, projects);
  await select(owner, project, original.title);
  await evidence(org, owner, "projects");
  const edited = await revise(org, owner, original);
  await destination(org, owner, tasks, brief, edited);
  await destination(org, owner, projects, project, edited);
  await protectedPublication(org, owner, reader, edited);
  await calendar(org, owner);
  await follow(org, owner, reader);
  await staleEditor(org, owner, reader);
  await rollback(org, owner, reader);
  await intervention(org, owner);
  await revoke(org, owner, reader);
}

export async function checkReferences(browser, base, codeFor) {
  const seed = setup(base);
  for (const size of ["desktop", "phone"]) {
    const contexts = [];
    const folder = mkdtempSync(join(tmpdir(), "maxitor-reference-"));
    try {
      const org = await organization(browser, seed, size, codeFor, folder, contexts);
      await journey(org);
      console.log("OK   References", size, "three refusals, one publication, Follow, rollback, recovery and revocation");
    } finally {
      await Promise.all(contexts.map(context => context.close()));
      rmSync(folder, { recursive: true, force: true });
    }
  }
}
