"use strict";
const scenes = {
  "Settings · Plugins": {
    installed: "Installed in Alpha", details: "Plugin details", checking: "Checking removal",
    readonly: "Following · Read only", denied: "Administration access lost",
  },
  "Cannot remove": {
    required: "4.1 · Required by another plugin", protected: "A note is still linked",
    pending: "Waiting for a release", unavailable: "Cannot verify links",
    delivery: "Pending event deliveries", changed: "Review changed before confirmation",
  },
  "Review and confirm": {
    confirm: "4.2 · Review and type the name", ready: "4.3 · Exact match",
    disabled: "Disabled installation", subscriber: "Removing a subscriber", long: "Long plugin name",
  },
  "Removal and history": {
    removing: "4.4 · Removal in progress", resumed: "Resumed after interruption",
    unknown: "Progress unavailable", removed: "4.5 · Removal history", market: "Available to install again", fresh: "New installation",
  },
};
const titles = Object.assign({}, ...Object.values(scenes));
const catalog = {
  notes: { title: "Notes", version: "0.22.0", color: "amber", text: "Write private drafts and publish notes for your organization.", name: "notes" },
  tasks: { title: "Tasks", version: "1.0.0", color: "blue", text: "Plan work and link published notes to a task.", name: "reference_tasks" },
  projects: { title: "Projects", version: "1.0.0", color: "violet", text: "Share a project brief with the team.", name: "reference_projects" },
  observer: { title: "Optional observer", version: "1.0.0", color: "teal", text: "Count events from connected plugins.", name: "optional_observer" },
  long: { title: "Engineering change requests and release decisions", version: "2.3.1", color: "violet",
    text: "Keep release decisions and their supporting material together.", name: "engineering_change_requests_and_release_decisions" },
};
const blocks = {
  required: ["Required by Projects", "Projects needs Notes even while Projects is disabled. Remove Projects first if you no longer need its data."],
  protected: ["A published note is still in use", "Remove the link in Tasks first. Disabling either plugin keeps the link active."],
  pending: ["Waiting for confirmation", "Tasks removed a link. Notes still needs to confirm the release. You can check again after it does."],
  unavailable: ["Link status unavailable", "Maxitor could not verify the links with Tasks. Try again when the plugin is available."],
  delivery: ["2 deliveries still need Notes", "Optional observer is waiting for one event and has not confirmed another. Review delivery in plugin details before trying again."],
  changed: ["The review has changed", "Another plugin started using Notes. Check the current dependencies before deciding again."],
};
const picker = document.querySelector("#scenario");
const frame = document.querySelector("#screen");
const params = new URLSearchParams(location.search);
const first = Object.hasOwn(titles, params.get("scenario")) ? params.get("scenario") : "confirm";
let size = params.get("size") === "phone" ? "phone" : "desktop";
let doc, scene, key, page, drawer, collapsed, typed, remaining, reviewing, timer, query, previous;
let detail, pendingInstall, removedIds, installationHistory, showLong;
const find = selector => doc.querySelector(selector);
const button = (label, action, variant = "secondary", disabled = false, extra = "") => UI.button
  .replace('type="button"', `type="button" data-act="${action}"${disabled ? " disabled" : ""} ${extra}`)
  .replace('data-variant="secondary"', `data-variant="${variant}"`).replace("@content", () => label);
const tile = item => `<span class="ptile" style="background:var(--mx-palette-${item.color})">${item.title[0]}</span>`;
const badge = status => `<span class="stt ${status}">${status === "removing" ? '<span class="spin"></span>' : ""}${status}</span>`;
const message = (title, text, tone = "info") =>
  `<div class="alert ${tone}" role="status">${tone === "info" ? UI.info : tone === "ok" ? UI.check : UI.alert}
    <div><strong>${title}</strong><p>${text}</p></div></div>`;
const close = () => button(UI.x, "close", "icon", false, 'aria-label="Close"');
const busy = () => ["removing", "resumed", "unknown"].includes(scene);

function reset(next) {
  clearTimeout(timer);
  scene = next;
  detail = pendingInstall = null;
  key = next === "subscriber" ? "observer" : next === "long" ? "long" : "notes";
  showLong = next === "long";
  removedIds = new Set(["removed", "market"].includes(next) ? [key] : []);
  installationHistory = next === "fresh" ? [key] : [...removedIds];
  page = next === "market" ? "market" : "installed";
  drawer = collapsed = false;
  typed = next === "ready" ? catalog[key].name : "";
  remaining = next === "resumed" ? 501 : 1501;
  query = "";
  previous = "installed";
  reviewing = next;
  draw();
}

function plugins() {
  const keys = ["notes", "tasks", "observer"];
  if (reviewing === "required") keys.push("projects");
  if (showLong) keys.unshift("long");
  return keys;
}
function state(id) {
  if (removedIds.has(id)) return "removed";
  if (id === key && busy()) return "removing";
  if (id === "projects" || (id === "notes" && reviewing === "disabled")) return "disabled";
  return "enabled";
}
function workspace(content) {
  const treeItem = (label, icon, current = false) => `<div class="mx-node top${current ? " on" : ""}" ${current ? 'aria-current="page"' : ""}>
    <span class="mx-node-icon">${icon}</span><span class="mx-node-title">${label}</span></div>`;
  const visible = plugins().filter(id => state(id) === "enabled");
  const tree = `<aside class="mx-tree${drawer ? " drawer" : collapsed ? " collapsed" : ""}" aria-label="Workspace">
    <div class="mx-tree-head"><button type="button" class="mx-tree-button" data-act="toggle" aria-label="Toggle sidebar">${I.panel}</button></div>
    ${collapsed && !drawer ? "" : `<div class="mx-tree-scroll mx-tree-root">
      ${visible.map(id => treeItem(catalog[id].title, I.note)).join("")}
      ${scene === "denied" ? "" : treeItem("Plugins", I.plugins, true)}</div>`}</aside>`;
  return `<header class="mx-top"><button class="mx-burger" data-act="drawer" aria-label="Navigation" aria-expanded="${drawer}">${UI.menu}</button>
    <span class="mx-logo"><span class="mx-logo-mark">M</span><span class="mx-logo-name">Maxitor</span></span>
    <span class="mx-org"><span class="mx-org-name"><span class="mx-org-kind">org</span> Alpha</span></span>
    <div class="mx-path"><span class="mx-path-step">Settings</span><span class="mx-path-sep">${UI.chevron}</span><span class="mx-path-step">Plugins</span></div>
    <div class="mx-slot-moment" inert>${UI.now}</div><span class="mx-avatar" style="background:var(--mx-palette-teal)">AM</span>
    </header><div class="mx-body">${tree}<main class="mx-panel">${content}</main>
    ${drawer ? '<div class="mx-veil" data-act="drawer"></div>' : ""}</div>`;
}

function progressText() {
  const text = scene === "unknown" ? "Progress unavailable. Checking again…" :
    `${remaining.toLocaleString("en-US")} records left${scene === "resumed" ? " · Resumed" : ""}`;
  return `<div class="progress-label" role="status">${text}</div>
    <p class="desc">Removal continues in the background. You can leave this page.</p>`;
}

function card(id, market = false, historical = false) {
  const item = catalog[id];
  const status = historical ? "removed" : state(id);
  const completed = status === "removed" && !market;
  const running = status === "removing";
  const actions = market ? button("Install", "install-" + id, "primary", busy() || (id === "projects" && removedIds.has("notes"))) :
    completed || running ? "" : button("Details", "details-" + id);
  return `<article data-key="${id}" class="prow">${tile(item)}
    <div class="pmain"><div class="ptitle"><strong>${item.title}</strong><span class="ver">${item.version}</span>
      ${market ? "" : badge(status)}</div>
      ${running ? progressText() : completed ? `<div class="pmeta">Removed from Alpha by Alex Morgan · 21 Dec 2026</div>
      <p class="desc">The installation record remains. Its data and past versions were erased.</p>` :
      `<p class="desc">${item.text}</p>`}</div>
    ${actions ? `<div class="pacts">${actions}</div>` : ""}</article>`;
}
function listing() {
  const live = plugins().filter(id => state(id) !== "removed");
  const pills = UI[page].replace("@installed", live.length).replace("@market", removedIds.size);
  const installed = `<div class="grid">${live.map(id => card(id)).join("")}</div>
    ${installationHistory.length ? `<section id="history"><div class="sec">Removed <span>· Installation history</span></div>
      <div class="grid">${installationHistory.map(id => card(id, false, true)).join("")}</div></section>` : ""}`;
  const market = removedIds.size ? `<div class="grid">${[...removedIds].map(id => card(id, true)).join("")}</div>` :
    `<div class="empty-st">All available plugins are installed.</div>`;
  return `<div class="mx-administration removal-page">${scene === "denied" ? "" : pills}
    <div class="removal-scroll"><section class="page marketplace-page"><div class="inner">
    ${scene === "denied" ? message("Access changed", "Only an administrator of Alpha can manage plugins.") : `
      <label class="search">${UI.search}<input id="search" aria-label="Search plugins" placeholder="Search plugins by name or description"></label>
      ${scene === "readonly" ? message("Following Leo", "Stop following to make changes.") : ""}
      ${scene === "removed" && page === "installed" ? message(catalog[key].title + " removed", "A new installation in Alpha will start empty.", "ok") : ""}
      ${scene === "fresh" && page === "installed" ? message(catalog[key].title + " installed", "This installation starts empty.", "ok") : ""}
      ${page === "market" ? market : installed}
      <p id="empty" class="empty-st" hidden>No matching plugins.</p>`}
    </div></section></div></div>`;
}
const footer = (...buttons) => `<div class="ft">${buttons.join("")}</div>`;
function sheet(item, heading, body, actions) {
  return `<div class="mx-administration admin-dialog-content"><section class="dlg sheet">
    <div class="grab"></div>
    <div class="summary">${tile(item)}<div><h2 id="heading" tabindex="-1">${heading}</h2>
      <p class="meta">Alpha · ${item.title} ${item.version}</p></div>${close()}</div>
    ${body}${actions}
  </section></div>`;
}

function effects(id) {
  if (id === "observer") return [
    ...(state("notes") === "enabled" ? [["Notes", "2 pending deliveries will close. A request already in progress may still finish."]] : []),
    ["Other plugins", "Their saved results will stay in place."],
  ];
  if (id !== "notes" || reviewing === "disabled") return [];
  return [
    ["tasks", "The note picker will disappear. Tasks and descriptions will stay."],
    ["observer", "New Notes events will stop. The saved count will stay."],
  ].filter(([other]) => state(other) === "enabled").map(([other, text]) => [catalog[other].title, text]);
}
function facts(rows) {
  if (!rows.length) return "";
  return `<dl class="consequences">${rows.map(([title, text]) =>
    `<div><dt>${title}</dt><dd>${text}</dd></div>`).join("")}</dl>`;
}
function profile(id) {
  const item = catalog[id];
  const status = state(id);
  return sheet(item, item.title,
    `<p>${item.text}</p>${facts([["Status", badge(status)], ["Plugin name", `<code>${item.name}</code>`],
      ["Access", status === "enabled" ? "Available to members of Alpha." : "Hidden from members. Saved data is retained."]])}
      ${scene === "readonly" ? message("Read only", "Stop following to manage plugins.") : ""}
      <div class="decision"><strong>Remove from Alpha</strong>
        <p>Review dependencies and data loss before confirming. To keep the data, disable the plugin instead.</p></div>`,
    footer(button("Close", "close"), button("Review removal", "review", "danger", scene === "readonly" || busy())));
}
function modal() {
  const item = catalog[key];
  if (pendingInstall) {
    const plugin = catalog[pendingInstall];
    return sheet(plugin, `Install ${plugin.title}?`,
      "<p>This will be a new installation in Alpha. The previous data cannot be recovered.</p>",
      footer(button("Cancel", "dismiss"), button("Install", "fresh", "primary")));
  }
  if (detail) return profile(detail);
  if (scene === "details") return profile(key);
  if (scene === "checking") return sheet(item, "Checking removal",
    `<p role="status"><span class="spin"></span> Checking dependencies, deliveries and links…</p>`, footer(button("Cancel", "close")));
  if (Object.hasOwn(blocks, scene)) {
    const [title, text] = scene === "unavailable" && key === "tasks"
      ? ["Link status unavailable", "Maxitor could not verify the links with Notes. Try again when the plugin is available."]
      : blocks[scene];
    const retry = scene === "changed" || scene === "unavailable" || scene === "pending";
    const extra = {
      required: [["Projects", badge("disabled") + " Requires Notes"]],
      delivery: [["Waiting", "1 event"], ["Awaiting confirmation", "1 event"]],
      protected: key === "tasks" ? [["Notes", "Still protects a note linked to a task."]] : [["Tasks", "Uses a published note in Alpha."]],
    };
    return sheet(item, scene === "changed" ? "Review again" : `Cannot remove ${item.title}`,
      `${message(title, text, "warn")}${facts(extra[scene] || [])}
        <p class="explain">Nothing has been removed. You’ll need to confirm again after this is resolved.</p>`,
      footer(button("Close", "close"), retry ? button("Check again", "recheck") : ""));
  }
  if (!["confirm", "ready", "subscriber", "long", "disabled"].includes(scene)) return "";
  const impact = effects(key);
  const scope = key === "notes" ? "All drafts, published notes and their past versions in Alpha will be permanently deleted." :
    key === "observer" ? "The event count and all data saved by this plugin in Alpha will be permanently deleted." :
    "All current and historical data for this plugin in Alpha will be permanently deleted.";
  return sheet(item, `Remove ${item.title}?`,
    `<p class="scope">${scope} Other organizations will keep their data. If you reinstall, you’ll start empty.</p>
    ${impact.length ? `<h3>What else changes</h3>${facts(impact)}` : ""}
    ${state(key) === "disabled" ? `<p class="explain">The plugin is disabled. Its data is still stored in Alpha.</p>` : ""}
    <div class="warning">${UI.alert}<span>Once removal starts, it cannot be cancelled.</span></div>
    <label class="typed" for="confirm">Type <code>${item.name}</code> to confirm</label>
    <input id="confirm" autocomplete="off" autocorrect="off" spellcheck="false" autocapitalize="off" aria-describedby="match" />
    <div id="match" aria-live="polite"></div>`,
    footer(button("Cancel", "close"), button("Remove permanently", "commit", "danger", true)));
}

function validate() {
  const input = find("#confirm");
  if (!input) return;
  const match = input.value === catalog[key].name;
  find('[data-act="commit"]').disabled = !match;
  const hint = find("#match");
  hint.className = match ? "matched" : "mismatch";
  hint.innerHTML = match ? UI.check + "Name matches" :
    input.value && !catalog[key].name.startsWith(input.value) ? "Enter the exact name shown above." : "";
}

function filter() {
  const cards = [...doc.querySelectorAll("article")];
  for (const card of cards) {
    const item = catalog[card.dataset.key];
    card.hidden = ![item.name, item.title, item.text].join(" ").toLowerCase().includes(query.trim().toLowerCase());
  }
  if (find("#history")) find("#history").hidden = !find("#history article:not([hidden])");
  if (find("#empty")) find("#empty").hidden = !query || cards.some(card => !card.hidden);
}

function draw(focus) {
  picker.value = scene;
  frame.classList.toggle("phone", size === "phone");
  for (const id of ["desktop", "phone"]) document.getElementById(id).setAttribute("aria-pressed", String(size === id));
  const url = new URL(location.href);
  url.searchParams.set("scenario", scene);
  url.searchParams.set("size", size);
  history.replaceState(null, "", url);
  document.title = titles[scene] + " · Maxitor";
  const dialog = find("#dialog");
  if (dialog.open) dialog.close();
  find("#app").innerHTML = workspace(listing());
  if (find("#search")) find("#search").value = query;
  filter();
  dialog.innerHTML = modal();
  if (dialog.innerHTML) {
    dialog.showModal();
    dialog.scrollTop = 0;
    if (find("#confirm")) find("#confirm").value = typed;
    validate();
    (focus && find(focus) || find("#heading")).focus({preventScroll:true});
  } else if (focus) find(focus)?.focus();
  if (drawer) find(".mx-tree-button").focus();
}

function go(next, focus) {
  detail = null;
  scene = next;
  draw(focus);
}
function advance() {
  remaining = Math.max(0, remaining - 1000);
  if (!remaining) {
    removedIds.add(key);
    installationHistory.unshift(key);
    if (key === "notes") reviewing = "installed";
    go("removed");
  } else {
    draw();
    timer = setTimeout(advance, 3500);
  }
}
function activate(action) {
  if (action === "close" && find('[data-act="dismiss"]')) return activate("dismiss");
  if (action === "close") {
    typed = "";
    const target = detail || key;
    if (detail) { detail = null; draw(`[data-act="details-${target}"]`); }
    else if (previous === "details" && scene !== "details") go("details", '[data-act="review"]');
    else go("installed", `[data-act="details-${target}"]`);
  } else if (action === "toggle" || action === "drawer") {
    if (drawer || action === "drawer") drawer = !drawer;
    else collapsed = !collapsed;
    draw(drawer ? ".mx-tree-button" : action === "drawer" ? ".mx-burger" : ".mx-tree-button");
  } else if (action.startsWith("details-")) {
    detail = action.substring(8);
    draw();
  } else if (action === "review" && scene !== "readonly" && !busy()) {
    key = detail || key;
    previous = "details";
    typed = "";
    const linkCheck = key === "tasks" && ["protected", "pending", "unavailable"].includes(reviewing);
    const blocked = linkCheck || (key === "notes" && Object.hasOwn(blocks, reviewing) &&
      !(reviewing === "required" && removedIds.has("projects")));
    const next = blocked ? reviewing :
      key === "observer" ? "subscriber" : key === "long" ? "long" : "confirm";
    go(next);
  } else if (action === "recheck") {
    typed = "";
    if (scene === "changed") { reviewing = "protected"; go("protected"); }
    else {
      reviewing = "confirm";
      go("confirm");
    }
  } else if (action === "commit" && find("#confirm")?.value === catalog[key].name) {
    query = typed = "";
    remaining = 2501;
    go("removing");
    timer = setTimeout(advance, 3500);
  } else if (action.startsWith("install-")) {
    pendingInstall = action.substring(8);
    draw();
  } else if (action === "dismiss") {
    const id = pendingInstall;
    pendingInstall = null;
    draw(`[data-act="install-${id}"]`);
  } else if (action === "fresh") {
    key = pendingInstall;
    removedIds.delete(key);
    pendingInstall = null;
    page = "installed";
    query = "";
    go("fresh");
  }
}
function changeTab(next) {
  page = next;
  query = "";
  draw('[aria-checked="true"]');
}
function bind() {
  doc = frame.contentDocument;
  const dialog = find("#dialog");
  const dismiss = () => activate(find('[data-act="dismiss"]') ? "dismiss" : "close");
  dialog.oncancel = event => { event.preventDefault(); dismiss(); };
  doc.addEventListener("click", event => {
    const control = event.target.closest("[data-act]");
    if (control && !control.disabled) return activate(control.dataset.act);
    const layer = event.target.closest(".mx-layer-pill button");
    if (layer) return changeTab(layer.getAttribute("aria-label") === "Marketplace" ? "market" : "installed");
    if (event.target === dialog) {
      const box = dialog.getBoundingClientRect();
      if (event.clientX < box.left || event.clientX > box.right || event.clientY < box.top || event.clientY > box.bottom) dismiss();
    }
  });
  doc.addEventListener("input", event => {
    if (event.target.id === "confirm") { typed = event.target.value; validate(); }
    if (event.target.id === "search") { query = event.target.value; filter(); }
  });
  doc.addEventListener("keydown", event => {
    if (event.key === "Escape" && drawer && !dialog.open) activate("drawer");
    if (event.target.closest(".mx-layer-pill") && ["ArrowRight", "ArrowLeft", "Home", "End"].includes(event.key)) {
      event.preventDefault();
      changeTab(event.key === "Home" ? "installed" : event.key === "End" ? "market" : page === "market" ? "installed" : "market");
    }
  });
  reset(first);
}

picker.innerHTML = Object.entries(scenes).map(([label, choices]) =>
  `<optgroup label="${label}">${Object.entries(choices).map(([value, name]) =>
    `<option value="${value}">${name}</option>`).join("")}</optgroup>`).join("");
picker.onchange = () => reset(picker.value);
for (const [id, offset] of [["prev", -1], ["next", 1]]) {
  const button = document.getElementById(id);
  button.innerHTML = UI.left;
  button.onclick = () => reset(picker.options[(picker.selectedIndex + offset + picker.length) % picker.length].value);
}
for (const id of ["desktop", "phone"]) {
  document.getElementById(id).onclick = () => {
    size = id;
    drawer = collapsed = false;
    draw();
  };
}
document.querySelector("#reset").onclick = () => reset(scene);
frame.onload = bind;
frame.srcdoc = `<!doctype html><html lang="en"><head><meta charset="utf-8">${document.querySelector("#production").innerHTML}</head>
  <body><div class="mx-frame" id="app"></div><dialog id="dialog" class="mx-dialog" aria-labelledby="heading"></dialog></body></html>`;
