// The outer preview owns the URL. Only the workspace and its actions run inside #screen.
"use strict";
const scenarios = {
  "Tasks, Projects and Calendar": {
    task: "Tasks · Two attachments",
    project: "Projects · Required brief",
    calendar: "Calendar · Two providers",
    empty: "Tasks · No attachments",
    pick: "Tasks · Choose a published note",
    "pick-loading": "Tasks · Loading notes",
    "pick-empty": "Tasks · Empty search",
    "pick-error": "Tasks · Search unavailable",
    replace: "Tasks · Replace one attachment",
    duplicate: "Tasks · Same note in two slots",
    remove: "Tasks · Remove one link",
    stale: "Tasks · Another editor saved first",
    offline: "Tasks · Notes offline",
    releasing: "Tasks · Removed while offline",
    pending: "Tasks · Save pending",
    restored: "Tasks · Save confirmed",
    long: "Tasks · Long values",
    follow: "Tasks · Following a colleague",
    denied: "Tasks · Read access lost",
  },
  "Notes": {
    published: "Published · Open the linked note",
    draft: "Draft · Private deletion",
    publish: "Publish · Review changes",
    blocked: "Publish · Note in use",
    details: "Blockers · Accessible sources",
    restricted: "Blockers · Restricted access",
    unavailable: "Blockers · Cannot verify access",
    corrected: "Draft · Keep the linked note",
    conflict: "Publish · Concurrent text edit",
    ready: "Publish · Last link released",
    success: "Published · New revision",
    history: "History · Earlier revision",
    rollback: "History · Review rollback",
    "rollback-blocked": "History · Rollback refused",
    "rollback-ready": "History · Last link released",
    "rollback-ok": "History · Rollback published",
  },
  "Settings · Plugins": {
    plugins: "Installed plugins",
    plugin: "Tasks · Active connection",
    inactive: "Tasks · Notes unavailable",
    owner: "Notes · Protected objects",
    disable: "Disable Tasks · Keep existing links",
    enable: "Enable Tasks · Resume protection",
    "change-blocked": "Update Notes · Protection lost",
    required: "Disable Notes · Required dependency",
  },
  "Settings · Recovery": {
    recovery: "Inspect an unresolved operation",
    "recovery-loading": "Loading pending operations",
    "recovery-empty": "No pending operations",
    "recovery-offline": "Source unavailable",
    "recovery-denied": "No inspection permission",
    "recovery-readonly": "Inspection only",
    retry: "Retry an existing step",
    retried: "Retry scheduled",
    verify: "Verify a cancellation",
    repair: "Review a verified cancellation",
    repaired: "Audit · Reservation released",
    "repair-missing": "Audit · Missing evidence",
    "repair-stale": "Audit · Changed operation",
    "repair-live": "Audit · Active link",
  },
};
const picker = document.querySelector("#scenario");
const frame = document.querySelector("#screen");
const params = new URLSearchParams(location.search);
const groups = Object.values(scenarios);
const names = Object.assign({}, ...groups);
const first = Object.hasOwn(names, params.get("scenario")) ? params.get("scenario") : "task";
let size = params.get("size") === "phone" ? "phone" : "desktop";
let scene = first, data, doc, focusAfter = null;
const find = selector => doc.querySelector(selector);
const inGroup = index => Object.hasOwn(groups[index], scene);
const esc = value => String(value).replaceAll("&", "&amp;").replaceAll("<", "&lt;")
  .replaceAll(">", "&gt;").replaceAll('"', "&quot;").replaceAll("'", "&#39;");
const button = (label, key, variant = "secondary", disabled = false, extra = "") =>
  UI.button.replace('type="button"', `type="button" data-act="${key}"${disabled ? " disabled" : ""} ${extra}`)
    .replace('data-variant="secondary"', `data-variant="${variant}"`).replace("@content", () => label);
const row = (...buttons) => `<div class="ref-buttons">${buttons.join("")}</div>`;
const closeButton = (key = "close") => button(UI.x, key, "icon", false, 'aria-label="Close"');
const notice = (title, lines = "", tone = "info", action = "") =>
  `<div class="alert ${tone} ref-alert" role="${tone === "bad" ? "alert" : "status"}">
    ${tone === "ok" ? UI.check : tone === "info" ? UI.info : UI.alert}
    <div><strong>${title}</strong>${lines ? `<p>${lines}</p>` : ""}${action}</div></div>`;
const heading = (text, key = "close") => `<div class="ref-heading">
  <h2 id="heading" tabindex="-1">${text}</h2>${closeButton(key)}</div>`;
const badge = (word, tone) => `<span class="stt ${tone}">${word}</span>`;
const disk = (colour, sign, label, size = 9) =>
  `<span class="ref-disk" role="img" aria-label="${label}">${statusDiskSvg(`var(--mx-palette-${colour})`, sign, size)}</span>`;

function newExample(next) {
  data = {
    source: "task", slot: 0, choice: 8, target: 7, back: "task", plugin: "task",
    links: {task: [7, 8], project: [7], calendar: [9, 42]},
    drafts: {},
    publication: {subject: "Release checklist", comment: "Add the rollout owner and retire the old checklist."},
    rollback: {subject: "Restore the earlier checklist", comment: "Return to the plan agreed on 17 December."},
    noteAccess: true, keep: false, published: false, rolled: false,
    closed: false, drawer: false, folded: false, search: "", filter: "",
    blocked: false, history: false, message: "", reason: "The source cancelled the save.",
    disabled: new Set(), market: false,
  };
  seedSource(next);
  seedNotes(next);
  seedAdmin(next);
  show(next);
}

function frameTree() {
  const treeItem = (name, caption, icon, active, depth = 0, folder = false) =>
    `<button type="button" data-act="${name}" class="mx-node${depth ? "" : " top"}${active ? " on" : ""}"
       ${active ? 'aria-current="page"' : ""} ${folder ? `aria-expanded="${!data.folded}"` : ""}
       style="padding-left:${depth ? "var(--mx-tree-slot)" : "var(--mx-space-3)"}">
       ${folder ? `<span class="mx-node-fold${data.folded ? " shut" : ""}">${I.chev}</span>` : ""}
       <span class="mx-node-icon">${icon}</span><span class="mx-node-title">${caption}</span></button>`;
  const drafts = draftView();
  const tree = `<div class="mx-tree-scroll mx-tree-root">
    ${Object.entries(sources).filter(([k]) => sourceVisible(k)).map(([key, item]) =>
      treeItem("nav-" + key, item.name, I.note, inGroup(0) && key === data.source)).join("")}
    ${!data.noteAccess || data.offline || data.disabled.has("notes") ? "" : treeItem("fold", "Notes", I.note, false, 0, true) +
      (data.folded ? "" : treeItem("nav-draft", "Draft", I.note, inGroup(1) && drafts, 1)
        + treeItem("nav-published", "Published", I.note, inGroup(1) && !drafts, 1))}
    ${treeItem("plugins", "Plugins", I.plugins, inGroup(2) || inGroup(3))}
  </div>`;
  return `<aside class="mx-tree${data.drawer ? " drawer" : ""}${data.closed && !data.drawer ? " collapsed" : ""}" aria-label="Workspace">
    <div class="mx-tree-head"><button class="mx-tree-button" type="button" data-act="toggle" aria-label="Toggle sidebar">${I.panel}</button>
    ${data.closed && !data.drawer ? "" : `<button type="button" class="mx-tree-button" data-act="back" aria-label="Go back">${I.back}</button>`}</div>
    ${data.closed && !data.drawer ? "" : tree}</aside>`;
}

function workspace(content) {
  const path = inGroup(0) ? [sources[data.source].name, sources[data.source].id] :
    inGroup(1) ? ["Notes", "December launch", draftView() ? "Draft" : "Published"] : ["Settings", "Plugins"];
  const time = data.history ? UI.past : UI.now;
  const following = scene === "follow" ? `<div class="mx-follow-status">Following <strong>Leo</strong></div>` : "";
  return `<header class="mx-top"><button class="mx-burger" data-act="drawer" aria-label="Navigation" aria-expanded="${data.drawer}">${UI.menu}</button>
    <span class="mx-logo"><span class="mx-logo-mark">M</span><span class="mx-logo-name">Maxitor</span></span>
    <span class="mx-org"><span class="mx-org-name"><span class="mx-org-kind">org</span> Atlas</span></span>
    <div class="mx-path">${path.map(name => `<span class="mx-path-step">${name}</span>`)
      .join(`<span class="mx-path-sep">${UI.chevron}</span>`)}</div>
    ${following}<div class="mx-slot-moment">${time}</div><span class="mx-avatar" style="background:var(--mx-palette-teal)">AM</span>
    </header><div class="mx-body">${frameTree()}<main class="mx-panel">${content}</main>
    ${data.drawer ? '<div class="mx-veil" data-act="drawer"></div>' : ""}</div>`;
}

function reflect() {
  picker.value = scene;
  frame.classList.toggle("phone", size === "phone");
  for (const id of ["desktop", "phone"]) document.getElementById(id).setAttribute("aria-pressed", String(size === id));
  const url = new URL(location.href);
  url.searchParams.set("scenario", scene);
  url.searchParams.set("size", size);
  history.replaceState(null, "", url);
  document.title = names[scene] + " · Maxitor";
}

function show(next, focus = null) {
  scene = next;
  reflect();
  const modal = find("#dialog");
  if (modal.open) modal.close();
  const view = inGroup(0) ? sourceView() : inGroup(1) ? notesView() : pluginView();
  const app = find("#app");
  app.dataset.scene = scene;
  app.innerHTML = workspace(view.body);
  if (data.filter && find("#plugin-search")) filterPlugins();
  modal.innerHTML = view.dialog || "";
  if (view.dialog) {
    modal.showModal();
    modal.scrollTop = 0;
  }
  const target = find(focus || view.focus || (view.dialog ? "#heading" : "#title"));
  if (target) {
    target.focus({ preventScroll: true });
    if (focus || view.focus) target.scrollIntoView({ block: "nearest" });
  }
  if (data.drawer) find(".mx-tree-button").focus();
  focusAfter = view.close || null;
}

function activate(act) {
  if (act === "close") return focusAfter?.();
  if (act === "drawer") {
    data.drawer = !data.drawer;
    show(scene, data.drawer ? null : ".mx-burger");
  } else if (act === "toggle") {
    if (data.drawer) return activate("drawer");
    data.closed = !data.closed;
    show(scene, ".mx-tree-button");
  } else if (act === "fold") {
    data.folded = !data.folded;
    show(scene, '[data-act="fold"]');
  } else if (act === "back") {
    data.drawer = false;
    activate(inGroup(1) ? "nav-" + data.back : inGroup(0) ? "nav-published" : "nav-task");
  } else if (act.startsWith("nav-") || act === "plugins") {
    const next = act.replace("nav-", "");
    if ((next === "published" || next === "draft") && (!data.noteAccess || data.offline || data.disabled.has("notes"))) return;
    if (Object.hasOwn(sources, next) && !sourceVisible(next)) return;
    data.drawer = false;
    data.history = false;
    data.message = "";
    data.blocked = false;
    data.filter = "";
    if (Object.hasOwn(sources, next)) data.source = next;
    if (next === "published") data.target = null;
    if (next === "task" && data.pending) return show("pending");
    if (next === "task" && data.offline) return show(data.deferred.length ? "releasing" : "offline");
    show(next);
  } else if (inGroup(0)) sourceAction(act);
  else if (inGroup(1)) notesAction(act);
  else pluginAction(act);
}

function timeAction(button) {
  if (button.disabled || scene === "follow") return;
  if (data.history) {
    data.history = false;
    data.target = null;
    show("published");
  } else if (inGroup(1)) {
    data.history = true;
    show("history");
  }
}

function bind() {
  doc = frame.contentDocument;
  doc.addEventListener("click", event => {
    const active = event.target.closest("[data-act]");
    if (active && !active.disabled) activate(active.dataset.act);
    else if (event.target.closest(".mx-pill button")) timeAction(event.target.closest("button"));
    else if (event.target.closest(".mx-layer-pill button")) toggleMarket(event.target.closest("button"));
    else if (event.target === find("#dialog")) {
      const bounds = event.target.getBoundingClientRect();
      if (event.clientY < bounds.top || event.clientY > bounds.bottom || event.clientX < bounds.left || event.clientX > bounds.right) activate("close");
    }
  });
  doc.addEventListener("input", event => {
    const input = event.target;
    if (input.id === "find-note") {
      data.search = input.value;
      filterTargets();
    } else if (input.id === "plugin-search") {
      data.filter = input.value;
      filterPlugins();
    } else if (input.dataset.draft) {
      data.drafts[data.source][input.dataset.draft] = input.value;
      find('[data-act="save-text"]').textContent = "Save description";
    } else if (input.dataset.value === "reason") {
      data.reason = input.value;
      find('[data-act="commit-repair"]').disabled = !data.reason.trim();
    } else if (input.dataset.value) {
      const form = data.history ? data.rollback : data.publication;
      form[input.dataset.value] = input.value;
      if (find('[data-act="submit"]')) find('[data-act="submit"]').disabled = !form.subject.trim() || !form.comment.trim();
    }
  });
  doc.addEventListener("keydown", event => {
    if (event.key === "Escape" && data.drawer && !find("#dialog").open) activate("drawer");
    const layer = event.target.closest(".mx-layer-pill button");
    if (layer && ["ArrowRight", "ArrowLeft", "Home", "End"].includes(event.key)) {
      event.preventDefault();
      toggleMarket(layer, event.key);
    }
  });
  find("#dialog").addEventListener("cancel", event => { event.preventDefault(); activate("close"); });
  newExample(first);
}

picker.innerHTML = Object.entries(scenarios).map(([label, choices]) =>
  `<optgroup label="${label}">${Object.entries(choices).map(([key, name]) =>
    `<option value="${key}">${name}</option>`).join("")}</optgroup>`).join("");
picker.onchange = () => newExample(picker.value);
for (const [id, offset] of [["prev", -1], ["next", 1]]) {
  const control = document.getElementById(id);
  control.innerHTML = UI.left;
  control.onclick = () => newExample(picker.options[(picker.selectedIndex + offset + picker.length) % picker.length].value);
}
for (const id of ["desktop", "phone"]) {
  document.getElementById(id).onclick = () => {
    size = id;
    data.drawer = false;
    data.closed = false;
    show(scene);
  };
}
document.querySelector("#reset").onclick = () => newExample(scene);
frame.onload = bind;
frame.srcdoc = `<!doctype html><html lang="en"><head><meta charset="utf-8">${document.querySelector("#production").innerHTML}</head>
  <body><div class="mx-frame" id="app"></div><dialog id="dialog" class="mx-dialog" aria-labelledby="heading"></dialog></body></html>`;
