"use strict";
const catalog = {
  task: {name: "Tasks", id: "io.test.reference-tasks", version: "1.0.0", colour: "blue",
    description: "Plan work and attach published notes to a task."},
  project: {name: "Projects", id: "io.test.reference-projects", version: "1.0.0", colour: "violet",
    description: "Share a project brief with everyone on the team."},
  calendar: {name: "Calendar", id: "io.test.reference-calendar", version: "1.0.0", colour: "teal",
    description: "Schedule a meeting and link it to notes and tasks."},
  notes: {name: "Notes", id: "io.github.bystrovmaxim.notes", version: "0.22.0", colour: "amber",
    description: "Create personal drafts and publish notes for the organization."},
};
const fields = pairs => `<dl class="plugin-fields">${pairs.map(([label, value]) => `<dt>${label}</dt><dd>${value}</dd>`).join("")}</dl>`;
const tile = (item, large = false) => `<span class="ptile${large ? " lg" : ""}" style="background:var(--mx-palette-${item.colour})">${item.name[0]}</span>`;
const category = item => item === catalog.notes ? "Maxitor marketplace" : "Private to Atlas";
const enabled = key => !data.disabled.has(key);
function seedAdmin(next) {
  data.operatorView = ["recovery-denied", "recovery-readonly"].includes(next) ? next : "recovery";
  if (["owner", "required", "change-blocked"].includes(next) || Object.hasOwn(groups[3], next)) data.plugin = "notes";
  if (next === "enable") data.disabled.add("task");
  if (next === "inactive") {
    data.disabled.add("project");
    data.disabled.add("notes");
  }
}
function pluginPage() {
  const pills = UI[data.market ? "market" : "installed"].replace("@installed", "4").replace("@market", "1");
  const cards = Object.entries(catalog).filter(([key]) => !data.market || key === "notes").map(([key, item]) => {
    const flag = enabled(key);
    return `<div class="prow" data-code="${item.id}">${tile(item)}
      <div class="pmain"><div class="ptitle"><button class="plink" type="button" data-act="plugin-${key}">${item.name}</button>
      <span class="ver">${item.version}</span>${flag ? badge("enabled", "enabled") : badge("disabled", "disabled")}</div>
      <p class="desc">${item.description}</p></div>
      <div class="pacts">${button("Details", "plugin-" + key)}${button(flag ? "Disable" : "Enable", "review-" + key)}</div></div>`;
  });
  return `<div class="mx-administration ref-admin">${pills}
    <div class="ref-scroll"><section class="page marketplace-page"><div class="inner">
      <label class="search">${UI.search}<input id="plugin-search" value="${esc(data.filter)}" aria-label="Search plugins" placeholder="Search plugins by name, ID or description"></label>
      <div class="grid">${cards.join("")}</div>
      <div class="mx-card ref-empty" id="no-plugins" hidden>No matching plugins.</div>
    </div></section></div></div>`;
}
function filterPlugins() {
  const cards = [...doc.querySelectorAll(".prow")];
  for (const card of cards) card.hidden = !(card.dataset.code + " " + card.textContent).toLowerCase().includes(data.filter.toLowerCase());
  find("#no-plugins").hidden = cards.some(card => !card.hidden);
}
function toggleMarket(control, key) {
  data.market = key === "Home" ? false : key === "End" ? true :
    key ? !data.market : control.getAttribute("aria-label") === "Marketplace";
  data.filter = "";
  show("plugins", 'button[aria-checked="true"]');
}
function pluginProfile() {
  const key = data.plugin, item = catalog[key], live = enabled(key);
  const peers = key === "notes" ? ["task", "project", "calendar"] : key === "calendar" ? ["notes", "task"] : ["notes"];
  const uses = peers.map(peer => {
    const active = live && enabled(peer);
    const mandatory = [key, peer].includes("project");
    const name = key === "notes" ? peer : key;
    const effect = name === "project" ? "Project brief" : name === "task" ? "Task attachments" :
      peer === "task" ? "Related task" : "Supporting note";
    return `<div class="plugin-peer">${tile(catalog[peer])}<div>
      <div class="plugin-fact"><strong>${catalog[peer].name}</strong>
      <span class="${active ? "plugin-sending" : "plugin-gap"}">${active ? UI.check : UI.info}${active ? "Active" : "Inactive"}</span></div>
      <p>${effect} · ${mandatory ? "Required" : "Optional"}</p></div></div>`;
  }).join("");
  const impact = key === "notes" ? "A published note stays available while another plugin links to it." :
    !live || !enabled("notes") ? "New links are unavailable. Existing links still protect their notes." :
    "Each saved link keeps the published note available until the link is removed.";
  const recovery = key === "notes" ? `<section><h4>Recovery</h4>
    <p class="desc">Check pending link changes for Notes in Atlas.</p>
    ${button("Inspect operations", data.operatorView, "link")}</section>` : "";
  return `<div class="panel plugin-profile">
    <header>${tile(item, true)}<div><h3 id="heading" tabindex="-1">${item.name}</h3>
      <div class="plugin-release">Version ${item.version} ${live ? badge("enabled", "enabled") : badge("disabled", "disabled")} ${category(item)}</div></div>
      ${closeButton()}</header>
    <div class="plugin-overview"><div class="plugin-main"><p class="desc">${item.description}</p>
      <section><h4>Pages</h4><div class="plugin-path">${I.note}${item.name}</div><p>Members · ${live ? "Available in the sidebar" : "Appears when enabled"}</p></section>
      <section class="plugin-access"><h4>${key === "notes" ? "Links to published notes" : "Protected links"}</h4>
        <p>${impact}</p>${uses}</section>${recovery}
    </div><aside class="plugin-meta" aria-label="Installation and package">
      <section><h4>Installation</h4>${fields([["Organization", "Atlas"], ["Installed by", "Anna Morozova"], ["Installed on", "20 Dec, 09:15"]])}</section>
      <section><h4>Package</h4>${fields([["Plugin ID", `<code>${item.id}</code>`],
        ["Package URL", `<code>pkg:generic/${item.id.split(".").at(-1)}@${item.version}</code>`],
        ["SHA-256", '<code class="plugin-digest">8c2cd531b5fa48216edcf06ab086fbc644a39d925061ef3a489fd483ec59a874</code>']])
        .replace('class="plugin-fields"', 'class="plugin-fields plugin-package"')}</section>
      <section><h4>Database</h4>${fields([["Deployment", "Deployed"]])}</section>
    </aside></div>
    <div class="pf">${button("Close", "close")}${button(live ? "Disable" : "Enable", "review-" + key)}</div></div>`;
}
function reviewChange() {
  const change = scene === "change-blocked", needs = scene === "required";
  const item = catalog[data.plugin];
  const verb = scene === "enable" ? "Enable" : change ? "Update" : "Disable";
  const blocked = change || needs || scene === "enable" && data.plugin === "project" && !enabled("notes");
  const problem = change ? "The proposed version no longer supports protected notes. Choose a compatible version." :
    "Projects requires Notes. Enable Notes first or keep Projects disabled.";
  const before = scene === "enable" ? "Unavailable" : "Available";
  const after = change ? "Unsupported" : scene === "enable" ? "Available" : "Unavailable";
  return `<div class="dlg sheet plugin-access">
    <div class="plugin-install-heading">${tile(item, true)}<div>
      <h3 id="heading" tabindex="-1">${verb} ${item.name}?</h3>
      <div class="by">Atlas · ${category(item)}</div></div></div>
    ${blocked ? notice("Change blocked", problem + " The current setup stays in place.", "bad") :
      `<p>${scene === "enable" ? "Saved links will be checked again before pending work resumes." :
        "The plugin will leave the sidebar. Its saved links will continue to protect their targets."}</p>`}
    <section class="plugin-effects"><h4>Protected links</h4>
      <table><thead><tr><th scope="col">Effect</th><th scope="col">Current</th><th scope="col">Proposed</th></tr></thead>
      <tbody><tr><th scope="row">New links</th><td>${before}</td><td>${after}</td></tr>
      <tr><th scope="row">Existing links</th><td>Protected</td><td>${change ? "At risk" : "Protected"}</td></tr></tbody></table>
    </section>
    <div class="ft">${button(blocked ? "Back to details" : "Cancel", "close")}
      ${blocked ? "" : button(verb, "confirm-change", scene === "enable" ? "primary" : "danger")}</div></div>`;
}

const refusedRepair = {
  "repair-missing": "Tasks has no final record of this save. The reservation stays in place.",
  "repair-stale": "The operation changed after review. Inspect the current decision before trying again.",
  "repair-live": "Tasks confirmed that the link is active. Its protection stays in place.",
};
function recoveryPanel() {
  const shell = (title, content) => `<div class="dlg sheet plugin-access">
    ${heading(title)}<p class="ref-caption">Atlas · Notes · Link recovery</p>${content}</div>`;
  if (scene === "recovery-denied") return shell("Inspection unavailable",
    notice("Permission required", "Ask an authorized operator for help with this installation.", "warn") + row(button("Close", "close")));
  if (scene === "recovery-loading") return shell("Pending operations", notice("Checking current status…") + row(button("Refresh", "recovery")));
  if (scene === "recovery-empty") return shell("Pending operations", notice("No pending operations", "", "ok") + row(button("Done", "close")));
  if (scene === "recovery-offline") return shell("Pending operations", notice("Can’t reach Tasks",
    "The outcome is unknown. Existing protections stay in place.", "warn") + row(button("Close", "close"), button("Check again", "recovery", "primary")));
  const success = scene === "repaired", refusal = refusedRepair[scene], review = scene === "repair";
  const readonly = scene === "recovery-readonly";
  const operation = `<div class="ref-evidence">${fields([["Source", "Tasks · Task 42"], ["Target", "Notes · Note 8"],
    ["Operation", "<code>00000000-0000-4000-8000-000000000021</code>"],
    ["Attachment", "<code>00000000-0000-4000-8000-000000000022</code>"],
    ["Protection", success ? "Released" : scene === "repair-live" ? "Confirmed" : "Reserved"],
    ["Last result", success || review ? "Save cancelled by Tasks" : refusal ? "Repair refused" : "No confirmation received"],
    ["Last checked", "20 Dec 2026, 10:16 UTC"]])}</div>`;
  if (success || refusal) return shell(success ? "Reservation released" : "Repair refused",
    notice(success ? "Cancellation verified" : "No protection was removed", refusal || "Only the abandoned reservation was released.", success ? "ok" : "warn")
    + `<h4>Audit record</h4>`
    + fields([["Operator", "Anna Morozova"], ["Decision", success ? "Released" : "Refused"],
      ["Reason", esc(data.reason)], ["Recorded", "20 Dec 2026, 10:17 UTC"]])
    + operation + row(button(success ? "Done" : "Inspect again", success ? "recovery-empty" : "recovery", "primary")));
  if (review) return shell("Release this reservation?",
    notice("Tasks verified the cancellation", "This save can no longer complete. Notes will check the decision again before releasing.", "ok")
    + operation + `<label>Reason for repair<textarea rows="2" data-value="reason">${esc(data.reason)}</textarea></label>`
    + row(button("Cancel", "recovery"), button("Release reservation", "commit-repair", "primary", !data.reason.trim())));
  if (scene === "verify") return shell("Verify cancellation",
    `<p>Ask Tasks to verify that this exact save was cancelled and can no longer finish.</p>${operation}`
    + row(button("Cancel", "recovery"), button("Verify", "repair", "primary")));
  if (scene === "retry" || scene === "retried") return shell(scene === "retry" ? "Retry this operation?" : "Retry scheduled",
    notice(scene === "retry" ? "Check the existing operation again" : "Tasks will retry the confirmation",
      "The original edit will never be repeated.", "info") + operation +
    (scene === "retry" ? row(button("Cancel", "recovery"), button("Schedule retry", "retried", "primary")) : row(button("Done", "close"))));
  return shell("Pending operation", notice("Confirmation pending",
    "The reservation still protects the note. Automatic retries have stopped.", "warn") + operation +
    (readonly ? notice("Inspection only", "You need additional permission to retry or repair.") + row(button("Close", "close")) :
      row(button("Verify cancellation", "verify"), button("Retry", "retry", "primary"))));
}
function pluginView() {
  const page = pluginPage();
  if (scene === "plugins") return {body: page, focus: "#plugin-search"};
  const details = ["plugin", "owner", "inactive"].includes(scene);
  const content = details ? pluginProfile() : inGroup(3) ? recoveryPanel() : reviewChange();
  return {body: page, dialog: `<div class="mx-administration admin-dialog-content">${content}</div>`,
    close: () => details ? show("plugins", `[data-act="plugin-${data.plugin}"]`) : show(data.plugin === "notes" ? "owner" : "plugin")};
}
function pluginAction(act) {
  if (act.startsWith("plugin-") || act.startsWith("review-")) {
    data.plugin = act.split("-")[1];
    if (act.startsWith("plugin-")) return show(data.plugin === "notes" ? "owner" : "plugin");
    if (data.plugin === "notes" && enabled("project") && enabled("notes")) return show("required");
    return show(enabled(data.plugin) ? "disable" : "enable");
  }
  if (act === "confirm-change") {
    if (enabled(data.plugin)) data.disabled.add(data.plugin);
    else {
      data.disabled.delete(data.plugin);
      if (data.plugin === "notes" && !data.offline && data.noteAccess) data.deferred = [];
    }
    return show(data.plugin === "notes" ? "owner" : "plugin");
  }
  if (act === "commit-repair") return show("repaired");
  if (Object.hasOwn(groups[3], act)) show(act);
}
