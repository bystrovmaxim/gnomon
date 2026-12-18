const app = document.querySelector("#app");
const dialog = document.querySelector("#dialog");
const scenario = document.querySelector("#scenario");
const simulate = document.querySelector("#simulate");
const picker = new URLSearchParams(location.search).get("scenario");
const mobile = matchMedia("(max-width: 520px)");
let state, drawer, level, collapsed, notice, proposal, opener;
const openItems = new Set();
const announce = text => { document.querySelector("#live").textContent = text; };
const here = () => new URL(location.hash.slice(1) || settings, "https://mock.invalid");
const path = () => here().pathname;
const query = () => here().searchParams.get("search") || "";
const browsingMarket = () => !state.past && here().searchParams.get("tab") === "market";
const ids = () => Object.keys(state.plugins).filter(id => browsingMarket() || state.selected[id]);
const matching = () => ids().filter(id => {
  const p = state.plugins[id];
  return [p.title, p.description, passport(id)].some(value => value.toLowerCase().includes(query().trim().toLowerCase()));
});
const focus = selector => document.querySelector(selector)?.focus({ preventScroll: true });

function resolvePage() {
  const current = path();
  const item = current.match(/^\/w\/atlas\/(dashboard|notes)\/items\/([\w-]+)(\/published)?$/);
  const missing = { kind: "missing", title: "No such page", trail: [] };
  if (current === settings && state.admin) return { kind: "settings", title: "Plugins", trail: ["Settings", "Plugins"] };
  if (current === root) return { kind: "root", title: "Atlas", trail: [] };
  if (current === notes && isOn("notes")) return { kind: "notes", title: "Notes", trail: ["Notes"] };
  if (current === overview && isOn("dashboard")) return { kind: "dashboard", title: "Overview", trail: ["Dashboard", "Overview"] };
  if (!item || !isOn("notes") || !Object.hasOwn(state.titles, item[2])) return missing;
  const [, kind, key, published] = item;
  if (kind === "dashboard" && (published || connection(state, kind).page !== "Visible")) return missing;
  const title = kind === "dashboard" ? "Dashboard" : published ? "Published" : "Draft";
  return { kind: "notes", title, key, trail: ["Notes", state.titles[key], title] };
}

function node(label, target, icon, top = false, indent = false) {
  const on = path() === target;
  return `<a class="mx-node${on ? " on" : ""}${top ? " top" : ""}${indent ? " subpage" : ""}"
    href="#${target}" title="${label}" ${on ? 'aria-current="page"' : ""}><span class="mx-node-fold"></span>
    <span class="mx-node-icon">${I[icon]}</span><span class="mx-node-title">${label}</span>
    ${top ? `<span class="mx-node-enter">${UI.chevron}</span>` : ""}</a>`;
}
function treeItem(key) {
  const shown = openItems.has(key);
  const target = notes + "/items/" + key;
  const children = !shown ? "" : node("Draft", target, "note", false, true) +
    node("Published", target + "/published", "note", false, true) +
    (connection(state, "dashboard").page === "Visible" ? node("Dashboard", itemPage(key), "note", false, true) : "");
  return `<button type="button" class="mx-node" data-act="fold:${key}" aria-expanded="${shown}">
    <span class="mx-node-fold ${shown ? "" : "shut"}">${I.chev}</span>
    <span class="mx-node-title" title="${state.titles[key]}">${state.titles[key]}</span></button>${children}`;
}
function sidebar() {
  const hide = collapsed && !mobile.matches;
  const heading = { settings: "Settings", notes: "Notes", dashboard: "Dashboard" }[level];
  const back = heading && !hide ? `<button class="mx-tree-button" data-act="root" aria-label="Back" title="Back">${I.back}</button>` : "";
  let content = "", foot = "";
  if (level === "settings") content = node("Plugins", settings, "plugins");
  else if (level === "notes") content = Object.keys(state.titles).map(treeItem).join("") || '<div class="mx-tree-empty">No items yet.</div>';
  else if (level === "dashboard") content = node("Overview", overview, "note");
  else {
    if (isOn("notes")) content += node("Notes", notes, "note", true);
    if (isOn("dashboard")) content += node("Dashboard", overview, "note", true);
    if (!content) content = '<div class="mx-tree-empty">Nothing here yet.<br>Plugins add their sections here.</div>';
    if (state.admin) foot = `<div class="mx-tree-foot mx-tree-root">${node("Settings", settings, "gear", true)}</div>`;
  }
  const caption = heading ? `<div class="mx-level-head"><span class="mx-level-icon">${level === "settings" ? I.gear : I.note}</span>
    <span class="mx-level-title">${heading}</span></div>` : "";
  return `${drawer ? '<button class="shade" aria-label="Close navigation" data-act="drawer"></button>' : ""}
    <aside class="mx-tree${hide ? " collapsed" : ""}${drawer ? " drawer" : ""}" aria-label="Organization navigation">
      <div class="mx-tree-head"><button class="mx-tree-button" data-act="collapse" aria-label="${hide ? "Expand" : "Collapse"} sidebar">${I.panel}</button>${back}</div>
      ${hide ? "" : caption + `<div class="mx-tree-scroll${heading ? "" : " mx-tree-root"}">${content}</div>` + foot}
    </aside>`;
}

function header(page) {
  const steps = page.trail.map(t => `<span class="mx-path-step" title="${t}">${t}</span>`).join(`<span class="mx-path-sep">${UI.chevron}</span>`);
  const time = ["settings", "notes"].includes(page.kind) && page.title !== "Dashboard";
  return `<div class="mx-top"><button class="mx-burger" data-act="drawer" aria-label="Navigation" aria-expanded="${drawer}">${UI.menu}</button>
    <a class="mx-logo" href="#${root}"><span class="mx-logo-mark">M</span><span class="mx-logo-name">Maxitor</span></a>
    <span class="mx-org"><a class="mx-org-name" href="#${root}"><span class="mx-org-kind">org</span> Atlas</a></span>
    <div class="mx-path">${steps}</div>${time ? `<div class="mx-slot-moment">${state.past ? UI.past : UI.now}</div>` : ""}
    <span class="mx-avatar" style="background:${colorOf("atlas")}" title="${state.admin ? "Administrator" : "Member"}">${state.admin ? "AM" : "JD"}</span></div>`;
}
function results() {
  if (state.name === "loading" && state.pending) return '<div class="blank" aria-busy="true"><span class="spin"></span> Loading plugins…</div>';
  const list = matching();
  if (list.length) return `<div class="grid">${list.map(card).join("")}</div>`;
  if (query()) return `<div class="blank">No matching plugins.${button("Clear search", "clear", "link")}</div>`;
  return `<div class="blank"><strong>No plugins installed</strong>${!state.past ? button("Browse marketplace", "market", "primary") : ""}</div>`;
}
function administration() {
  const tab = browsingMarket() ? "market" : "installed";
  const layers = state.past ? "" : UI[tab].replace("@installed", Object.keys(state.selected).length)
    .replace("@market", Object.keys(state.plugins).length);
  return `<div class="mx-administration"><section class="page marketplace-page">
    <div class="inner">${layers}
      <div class="search">${UI.search}<input id="search" type="text" aria-label="Search plugins" placeholder="Search plugins by name, ID or description"
        value="${escapeText(query())}"><button type="button" data-act="clear" class="clr" aria-label="Clear search" ${!query() ? "hidden" : ""}>${UI.x}</button></div>
      <div id="results">${results()}</div>
    </div></section></div>`;
}

function panel(page) {
  if (page.kind === "settings") return administration();
  if (page.kind === "missing") return `<div class="mx-panel-note" role="status"><div class="mx-big">404</div><b>No such page</b>
    Maxitor has no page at this address for you in this organization.<br><a href="#${root}">Back to the organization</a></div>`;
  if (page.kind === "root") return `<div class="mx-panel-note"><b>Atlas</b>Choose a page in the organization tree.</div>`;
  if (page.key && state.name === "stopped" && state.pending) {
    return `<div class="mx-panel-note" role="alert"><b>Page temporarily unavailable</b>${button("Retry", "recover")}</div>`;
  }
  return `<iframe title="${page.title}" sandbox="allow-same-origin"></iframe>`;
}

function frameDocument(page) {
  const styles = [...document.querySelectorAll("link[rel=stylesheet]")].filter(link =>
    /\/(tokens|panel|review)\.css$/.test(link.href)).map(link => link.outerHTML).join("");
  const card = (head, value) => `<section class="mx-card"><div class="mx-card-head">${head}</div><h1>${value}</h1></section>`;
  let body;
  if (page.key) {
    const title = state.titles[page.key];
    body = page.title === "Dashboard" ? card("Dashboard", title) : card(page.title, title);
  } else if (page.kind === "dashboard") {
    body = `<section class="mx-card"><div class="mx-card-head">Dashboard</div><h1>Overview</h1>
      <p>To see an item’s title when Notes is available, expand the item in Notes and choose Dashboard.</p></section>`;
  } else {
    body = Object.values(state.titles).map(title => card("Notes", title)).join("") || card("Notes", "No items yet");
  }
  return `<!doctype html><html lang="en"><head><meta charset="utf-8">${styles}</head>
    <body class="mx-panel-document"><main class="mx-page">${body}</main></body></html>`;
}

function render({ resetLevel = false, preserveScroll = false } = {}) {
  const scroll = preserveScroll ? app.querySelector("main")?.scrollTop : 0;
  const page = resolvePage();
  if (resetLevel || page.kind === "missing") {
    level = page.kind === "missing" ? "root" : page.kind;
    if (page.kind === "missing") openItems.clear();
    if (page.key) openItems.add(page.key);
  }
  const lock = state.follow ? `Following Anna. Changes are paused. ${button("Stop following", "stopFollow")}`
    : state.past && page.kind !== "missing" ? `Read-only · 17 Dec, 14:00 ${button("Return to Now", "now")}` : "";
  document.title = page.title + " · Atlas · Maxitor";
  app.innerHTML = `${header(page)}<div class="mx-body">${sidebar()}<main class="mx-panel" tabindex="-1">
    ${lock ? `<div class="notice">${lock}</div>` : ""}${notice ? `<div class="notice" role="status">${notice}${button("Dismiss", "dismiss", "link")}</div>` : ""}
    ${panel(page)}</main></div>`;
  if (state.follow) app.querySelectorAll(".mx-pill button").forEach(button => button.disabled = true);
  const frame = app.querySelector("iframe");
  if (frame) frame.srcdoc = frameDocument(page);
  app.querySelector("main").scrollTop = scroll || 0;
  const prompt = { lost: "Withdraw item access", stopped: "Restore service", loading: "Finish loading" }[state.name];
  simulate.hidden = !prompt || !state.pending;
  simulate.textContent = prompt || "";
  if (drawer) {
    app.querySelector("main").inert = true;
    focus(".drawer .mx-tree-button");
  }
}

function closeDialog() {
  proposal = null;
  dialog.close();
  dialog.replaceChildren();
  if (opener?.isConnected) opener.focus();
}
function modal(title, body, actions, id, profile = false) {
  if (!dialog.open) opener = document.activeElement;
  dialog.classList.toggle("catalog-profile", profile);
  const heading = id ? pluginHeading(id, title) : `<h2 id="heading" tabindex="-1">${title}</h2>`;
  dialog.innerHTML = `<div class="dialog-head">${heading}
    <button class="mx-tree-button" aria-label="Close dialog" data-act="close">${UI.x}</button></div>
    <div class="dialog-content">${body}</div><div class="actions">${actions}</div>`;
  if (!dialog.open) dialog.showModal();
  focus("#heading");
}
function details(id) {
  modal(nameOf(id), pluginProfile(id), commands(id, true), id, true);
}
function preview(id, command) {
  if (!writable() || resolvePage().kind !== "settings") return;
  proposal = review(state, id, command);
  const { body, actions } = reviewBody(proposal);
  const verb = proposal.approval ? "Review access for" : command === "revoke" ? "Withdraw access for" : verbs[command];
  modal(verb + " " + nameOf(id) + "?", body, actions, id);
}
function confirmReview() {
  if (!proposal || !writable() || proposal.blocker || (proposal.approval && !dialog.querySelector("#approve")?.checked)) return;
  const { id, command, after, queue, approval, caution } = proposal;
  if (proposal.expired || (state.pending && ["stale", "refused"].includes(state.name))) {
    state.pending = false;
    const stale = proposal.expired || state.name === "stale";
    proposal = null;
    modal(stale ? "Review the change again" : "Change refused",
      stale ? "The selection changed during review. Check the current effects before confirming. Nothing was saved."
        : "The change could not be applied. The current releases and pages remain available.",
      button("Cancel", "close") + button(stale ? "Review again" : "Retry", command + ":" + id, "primary"));
    return;
  }
  closeDialog();
  if (queue) {
    const current = state;
    state.selected[id] = "installing";
    if (approval) state.grant = true;
    navigate(settings);
    announce("Installing " + nameOf(id));
    setTimeout(() => {
      if (state !== current) return;
      const failed = state.name === "failed" && state.pending;
      if (failed) state.pending = false;
      const missing = caution && !isOn(state.plugins[id].required);
      state.selected[id] = failed || missing ? "failed" : "enabled";
      if (isOn(id)) state.installs[id] = { by: "Alex Morgan", date: "Just now" };
      if (dialog.open && dialog.classList.contains("catalog-profile")) {
        const openPlugin = dialog.querySelector("[data-profile]").dataset.profile;
        details(openPlugin);
      }
      if (resolvePage().kind === "settings") {
        notice = missing ? "A required plugin is disabled. Enable it and retry." :
          nameOf(id) + (failed ? " could not start. Retry the installation." : " is enabled.");
      }
      // A dialog keeps the reviewed proposal. Never silently replace it on a refresh.
      if (dialog.open && proposal) proposal.expired = true;
      render({ preserveScroll: true });
    }, 1250);
  } else {
    Object.assign(state, after);
    notice = command === "drop" ? "Failed installation dropped." : command === "revoke" ? "Journal access withdrawn."
      : approval ? "Journal access approved." : nameOf(id) + " is " + state.selected[id] + ".";
    render({ preserveScroll: true });
    focus("main");
  }
}

function writeRoute(destination, replace = false) {
  const url = new URL(location.href);
  url.searchParams.set("scenario", state.name);
  url.hash = destination;
  history[replace ? "replaceState" : "pushState"]({ scenario: state.name }, "", url);
}
function navigate(destination, replace = false) {
  if (dialog.open) closeDialog();
  drawer = false;
  notice = "";
  writeRoute(destination, replace);
  render({ resetLevel: true });
  focus("main");
}
function reset(name, destination) {
  if (dialog.open) closeDialog();
  state = fixture(presets.has(name) ? name : "disabled");
  scenario.value = state.name;
  openItems.clear();
  collapsed = false;
  navigate(destination || presets.get(state.name).path, true);
}
function selectTab(name) {
  const params = new URLSearchParams();
  if (name === "market") params.set("tab", name);
  if (query()) params.set("search", query());
  navigate(settings + (params.size ? "?" + params : ""));
  focus('[role="radio"][aria-checked="true"]');
}
function filter(value) {
  const url = here();
  if (value) url.searchParams.set("search", value);
  else url.searchParams.delete("search");
  writeRoute(url.pathname + url.search, true);
  document.querySelector("#results").innerHTML = results();
  document.querySelector("[data-act=clear].clr").hidden = !value;
  announce(matching().length + " results");
}

function time(past) {
  if (dialog.open) closeDialog();
  if (state.follow) return;
  state.past = past;
  notice = "";
  render();
  focus(".mx-pill-main");
}
function run(action, id) {
  if (Object.hasOwn(verbs, action)) return preview(id, action);
  switch (action) {
    case "details": return details(id);
    case "confirm": return confirmReview();
    case "close": return closeDialog();
    case "dismiss": notice = ""; break;
    case "clear": document.querySelector("#search").value = ""; filter(""); return focus("#search");
    case "market": return selectTab("market");
    case "drawer": drawer = !drawer; break;
    case "collapse":
      if (mobile.matches) drawer = false;
      else collapsed = !collapsed;
      break;
    case "root": level = "root"; break;
    case "fold":
      if (openItems.has(id)) openItems.delete(id);
      else openItems.add(id);
      render({ preserveScroll: true });
      return focus(`[data-act="fold:${id}"]`);
    case "stopFollow": state.follow = false; break;
    case "past": return time(true);
    case "now": return time(false);
    case "recover":
      // A second authorized request to the same item succeeds after recovery.
      state.pending = false;
      return render({ resetLevel: true });
  }
  render({ preserveScroll: true });
  if (action === "root") focus(".mx-tree .mx-node");
  if (action === "collapse" || action === "drawer") focus(mobile.matches && !drawer ? ".mx-burger" : ".mx-tree-button");
}
scenario.innerHTML = scenarios.map(([group, rows]) =>
  `<optgroup label="${group}">${rows.map(([id, title]) => `<option value="${id}">${title}</option>`).join("")}</optgroup>`).join("");
scenario.addEventListener("change", () => { reset(scenario.value); scenario.focus(); });
document.querySelector("#reset").onclick = () => reset(state.name);
simulate.onclick = () => {
  if (state.name === "lost") delete state.titles["r-17"];
  state.pending = false;
  render({ resetLevel: true });
};
document.addEventListener("click", event => {
  const link = event.target.closest("a[href^='#']");
  if (link && event.button === 0 && !event.metaKey && !event.ctrlKey && !event.shiftKey) {
    event.preventDefault();
    return navigate(link.hash.slice(1));
  }
  const control = event.target.closest("button");
  if (!control || control.disabled) return;
  if (control.dataset.act) return run(...control.dataset.act.split(":"));
  if (control.matches("[role=radio]")) return selectTab(control.ariaLabel === "Installed" ? "installed" : "market");
  if (control.matches(".mx-pill-arrow,.mx-pill-now")) return time(!state.past);
  if (control.matches(".mx-pill-main") && !state.follow) {
    modal("View at a moment", "<p>Earlier moments are read-only. The current permissions still apply.</p>",
      button("Cancel", "close") + (state.past ? button("Return to Now", "now", "primary") : button("17 Dec, 14:00", "past", "primary")));
  }
});
dialog.addEventListener("cancel", event => { event.preventDefault(); closeDialog(); });
dialog.addEventListener("change", event => {
  if (event.target.id === "approve") dialog.querySelector("[data-act=confirm]").disabled = !event.target.checked;
});
app.addEventListener("input", event => { if (event.target.id === "search") filter(event.target.value); });
document.addEventListener("keydown", event => {
  if (dialog.open) return;
  if (drawer && event.key === "Escape") return run("drawer");
  if (event.target.matches("[role=radio]") && ["Home", "End", "ArrowLeft", "ArrowRight"].includes(event.key)) {
    event.preventDefault();
    selectTab(event.key === "Home" || (event.key !== "End" && browsingMarket()) ? "installed" : "market");
  }
  if (event.shiftKey && event.target.tagName !== "INPUT" && app.querySelector(".mx-pill") &&
      ["ArrowLeft", "ArrowRight"].includes(event.key)) time(event.key === "ArrowLeft");
});
mobile.addEventListener("change", () => { drawer = false; render(); });
window.addEventListener("popstate", () => {
  if (dialog.open) closeDialog();
  const name = new URLSearchParams(location.search).get("scenario");
  if (name !== state.name) return reset(name, location.hash.slice(1));
  drawer = false;
  notice = "";
  render({ resetLevel: true });
});
reset(picker, location.hash.slice(1));
