const escapeText = text => String(text).replaceAll("&", "&amp;").replaceAll("<", "&lt;")
  .replaceAll(">", "&gt;").replaceAll('"', "&quot;");
const titleCase = word => word[0].toUpperCase() + word.slice(1);
const passport = id => id === "journal" ? UI.journalId : id === "report" ? "example.weekly-report" : "io.github.bystrovmaxim." + id;
function colorOf(code) {
  const palette = ["teal", "violet", "blue", "pink", "amber", "green", "red", "grey"];
  let h = 0;
  for (const ch of code) h = (h * 31 + ch.charCodeAt(0)) >>> 0;
  return "var(--mx-palette-" + palette[h % palette.length] + ")";
}
function button(label, action, variant = "secondary", disabled = false) {
  return UI.button.replace('type="button"', `type="button" data-act="${action}"${disabled ? " disabled" : ""}`)
    .replace('data-variant="secondary"', `data-variant="${variant}"`).replace("@content", () => label);
}
const writable = () => state.admin && !state.past && !state.follow;
const nameOf = id => state.plugins[id].title;
const isOn = id => state.selected[id] === "enabled";
function tile(id, large = false) {
  return `<span class="ptile${large ? " lg" : ""}" aria-hidden="true" style="background:${colorOf(passport(id))}">${nameOf(id)[0]}</span>`;
}
function status(label, good, blocked = false) {
  return `<span class="result ${good ? "yes" : blocked ? "bad" : ""}">${good ? UI.check : blocked ? UI.alert : UI.info}${label}</span>`;
}
function row(name, badge, detail = "") {
  return `<div class="dependency"><div class="line"><strong>${name}</strong>${badge}</div>${detail ? `<div class="detail">${detail}</div>` : ""}</div>`;
}
const group = (label, body) => body ? `<section class="group"><h4>${label}</h4>${body}</section>` : "";
function pluginHeading(id, title) {
  const current = state.selected[id];
  const badge = current ? `<span class="stt ${current}">${titleCase(current)}</span>` : "";
  return `<div class="identity">${tile(id, true)}<div>
    <h2 id="heading" tabindex="-1">${title}</h2>
    <div class="release">Version ${state.plugins[id].version}${badge}<span class="origin">Maxitor marketplace</span></div>
  </div></div>`;
}

function pluginRow(id, range, badge, detail) {
  const current = state.installs[id] ? versions(state.plugins[id].version) : "";
  const constraint = range ? `<span class="range">Requires${range}</span>` : "";
  return `<div class="dep related">${tile(id)}${row(nameOf(id) + current + constraint, badge, detail)}</div>`;
}
const versions = range => ` <span class="range">${range}</span>`;
function prerequisites(id) {
  const { required, events } = state.plugins[id];
  const plugins = required ? pluginRow(required, versions("≥1, &lt;2"), status(titleCase(state.selected[required] || "not installed"), isOn(required), !isOn(required))) : "";
  const extensions = events ? row("Events" + versions("≥1.4, &lt;2"), status(state.events ? "Available · 1.4.0" : "Missing", state.events, !state.events)) : "";
  return group("Required plugins", plugins) + group("Required extensions", extensions);
}

function pageDescription(link) {
  const page = state.plugins[link.consumer].page;
  if (!page) return "API access only. No attached pages.";
  if (link.page === "Target missing") return `${page} is unavailable under Notes items. This release has no place for the page. API access continues.`;
  if (link.page === "Visible") return `${page} appears under each readable Notes item.`;
  return `${page} is hidden under Notes items.`;
}
function reasonFor(link, selections, peer) {
  if (link.reason === "Inactive consumer") {
    const phase = selections[link.consumer];
    if (phase === "failed") return nameOf(link.consumer) + " failed to install";
    return nameOf(link.consumer) + " " + (phase || "not installed");
  }
  if (peer !== link.provider && ["Disabled", "Not installed", "Installing", "Installation failed"].includes(link.reason)) {
    return nameOf(link.provider) + " " + link.reason.toLowerCase();
  }
  return link.reason;
}
function connections(id) {
  let outgoing = "", incoming = "";
  for (const key of relationships(state, id)) {
    const link = connection(state, key);
    const reverse = key !== id;
    const peer = reverse ? key : link.provider;
    const range = reverse ? "" : versions("≥0.21, &lt;1");
    if (!reverse && !state.selected[id]) {
      const provider = state.selected[peer] || "not installed";
      const description = state.plugins[id].page
        ? "Adds a page to each readable Notes item when both plugins are active."
        : "API access only.";
      outgoing += pluginRow(peer, range, status(titleCase(provider), isOn(peer)), description);
      continue;
    }
    const reason = reasonFor(link, state.selected, peer);
    const text = link.reason === "Disabled" && link.page
      ? `Enable ${nameOf(link.provider)} to show ${state.plugins[key].page} alongside Draft and Published on each item you can read.`
      : pageDescription(link);
    const info = pluginRow(peer, range, status(reason, link.active), text);
    if (reverse) incoming += info;
    else outgoing += info;
  }
  return group("Optional plugins", outgoing) + group("Optional for", incoming);
}

const field = (term, value) => `<dt>${term}</dt><dd>${value}</dd>`;
const codeValue = value => `<code>${escapeText(value)}</code>`;
const section = (heading, content) => `<section class="profile-section"><h3>${heading}</h3>${content}</section>`;

function packageInfo(id) {
  const p = state.plugins[id];
  const purl = `pkg:generic/${p.project}@${p.version}`;
  return `<dl class="package">
    ${field("Plugin ID", codeValue(passport(id)))}
    ${field("Package URL", codeValue(purl))}
    ${p.digest ? field("SHA-256", `<code class="digest">${escapeText(p.digest)}</code>`) : ""}
  </dl>`;
}

function installationInfo(id) {
  const install = state.installs[id];
  const selected = state.selected[id];
  const timeline = install
    ? field("Installed by", install.by) + field("Installed on", install.date)
    : field("Status", selected ? titleCase(selected) : "Not installed");
  return section("Installation", `<dl class="facts">${field("Organization", "Atlas")}${timeline}</dl>`);
}

function storageInfo(id) {
  const p = state.plugins[id];
  if (p.tables === null) return section("Database", "<p>Table information unavailable.</p>");
  if (!p.tables.length) return section("Database", "<p>No business tables. Item data stays with its source.</p>");
  const schema = (p.schemaPrefix || id) + "_" + p.version.replaceAll(".", "_");
  const tables = p.tables.map(codeValue).join(", ");
  return section("Database", `<dl class="facts">
    ${field("Schema", codeValue(schema))}
    ${field("Database user", codeValue("plg_" + schema))}
    ${field("Deployment", state.installs[id] ? "Deployed" : "Pending")}
    </dl><dl class="package">${field("Tables (" + p.tables.length + ")", tables)}</dl>`);
}

function journalSources() {
  return group("Event sources", row("Maxitor", status("Sends events", true)) +
    (isOn("notes") ? row("Notes", status("Sends events", true)) : "") +
    (isOn("dashboard") ? row("Dashboard", status("No event support", false)) : ""));
}

function accessInfo(p) {
  if (p.protected) {
    const approval = state.grant ? "Approved" : "Approval required";
    return section("Access", row("Administrators only", status(approval, state.grant, !state.grant)) +
      `<p>${state.grant ? "" : "Once approved, "}${UI.grantScope} Earlier events are excluded.</p>${journalSources()}`);
  }
  const event = p.subscription;
  const incoming = event ? group("Incoming events",
    `<strong>${event.event}</strong><p>${event.purpose}</p><dl class="event-facts">
      ${field("Source", event.writer)}
      ${field("Channel", event.channel)}
      ${field("Level", event.level)}
      ${field("Receiver", codeValue(event.receiver))}
    </dl>`) : "";
  return section("Access", `<p>${p.access}</p>${incoming}`);
}

function pluginProfile(id) {
  const p = state.plugins[id];
  const route = p.sections.map(text => `<span>${escapeText(text)}</span>`).join(`<span class="mx-path-sep" aria-hidden="true">${UI.chevron}</span>`);
  const audience = p.protected ? "Administrators" : "Members";
  const pages = section("Pages", `<div class="page-route">${I.note}${route}</div>
    <p class="scope">${audience} · ${isOn(id) ? "Available in the sidebar" : "Appears when enabled"}</p>`);
  const platform = row("Maxitor" + versions("≥4.23, &lt;5"), status("Compatible · " + hostVersion, true));
  const requiredBy = Object.keys(state.plugins).filter(key => isOn(key) && state.plugins[key].required === id);
  const dependents = requiredBy.map(key => pluginRow(key, "", status("Enabled", true),
    `Disable ${nameOf(key)} before disabling ${p.title}.`)).join("");
  const compatibility = section("Requirements", platform + prerequisites(id) + group("Required by", dependents) + connections(id));
  const failure = state.selected[id] === "failed" ? '<div class="failure">Installation failed. Retry to activate this release.</div>' : "";
  return `<div class="profile-grid" data-profile="${id}">
    <div class="profile-main">${failure}<p class="about">${p.about || p.description}</p>
      ${pages}${compatibility}${accessInfo(p)}
    </div>
    <aside class="profile-meta" aria-label="Installation and package">
      ${installationInfo(id)}${section("Package", packageInfo(id))}${storageInfo(id)}
    </aside>
  </div>`;
}

function commands(id, details = false) {
  const command = operation(state, id);
  const locked = !writable();
  let result = details ? button("Close", "close") : button("Details", "details:" + id);
  if (!command) return result;
  if (command === "retry") result += button("Drop", "drop:" + id, "danger", locked);
  if (state.plugins[id].protected && isOn(id)) {
    if (state.grant) result += button("Withdraw journal access", "revoke:" + id, "danger", locked);
    result += button("Disable", "disable:" + id, "secondary", locked);
  }
  const label = state.plugins[id].protected ? "Review access" : verbs[command];
  return result + button(label, command + ":" + id, command === "disable" ? "secondary" : "primary", locked);
}

function card(id) {
  const p = state.plugins[id], current = state.selected[id];
  const heading = `<div class="pmain"><div class="ptitle"><button data-act="details:${id}">${p.title}</button>
    <span class="ver">${p.version}</span></div>${browsingMarket() ? '<div class="by">Maxitor marketplace</div>' : ""}</div>`;
  const badge = current ? `<span class="stt ${current}">${titleCase(current)}</span>` : "";
  const error = current === "failed" ? '<div class="failure">Installation failed. No new pages are active.</div>' : "";
  const actions = browsingMarket() && current ? button("Details", "details:" + id) : commands(id);
  return `<article class="mcard" aria-label="${p.title}" data-plugin="${id}">
    <div class="identity">${tile(id)}${heading}${badge}</div><p class="copy">${p.description}</p>${error}
    <div class="actions">${actions}</div></article>`;
}

function effectsTable(plan) {
  if (!plan.effects.length) return "";
  const effect = ({ before, after }) => {
    const changed = before.active !== after.active;
    const change = changed ? after.active ? "Connects" : "Disconnects" : after.active ? "Stays connected" : "Stays disconnected";
    const cells = (a, b) => `<span>${a}</span><strong>${b}</strong>`;
    const page = state.plugins[after.consumer].page;
    return `<section class="effect">
      <div class="line"><strong>${nameOf(after.consumer)} uses ${nameOf(after.provider)}</strong>
        ${status(change, changed && after.active, changed && !after.active)}</div>
      <div class="compare">
        <b></b><b>Current</b><b>After ${plan.queue ? "activation" : "confirmation"}</b>
        <span>Connection</span>${cells(reasonFor(before, state.selected), reasonFor(after, plan.after.selected))}
        ${page ? `<span>${page} page</span>${cells(before.page, after.page)}` : ""}
      </div>
      <div class="detail">${pageDescription(after)}</div>
    </section>`;
  };
  return `<h3>Optional connections</h3>${plan.effects.map(effect).join("")}`;
}
function journalReview(plan) {
  if (plan.command === "revoke") return `<p>All administrators will lose access, including open history views. Pending journal deliveries will stop.</p>`;
  if (!plan.approval) return "";
  return `<section class="consent"><h3>Journal access</h3><p>${UI.grantScope}</p>
    <p>Only Atlas administrators can read the journal. Earlier events are not imported.</p>
    ${packageInfo(plan.id)}
    ${journalSources()}
    ${state.grant ? "<p>Access is already approved for this release.</p>" : ""}
    <label><input type="checkbox" id="approve">I approve journal access for this release and all current and future event sources.</label>
    </section>`;
}

function reviewBody(plan) {
  const { id, command, adding, blocker, firstStep, caution, approval } = plan;
  const labels = { install: "Approve and install", retry: "Approve and retry", enable: "Approve and enable", revoke: "Confirm withdrawal" };
  const label = ((approval || command === "revoke") && labels[command]) || verbs[command];
  let body = "";
  if (blocker) body += `<div role="alert" class="failure">${blocker}</div>`;
  else {
    if (caution) body += `<div class="failure">${caution}</div>`;
    if (command === "drop") body += "<p>Drop the failed attempt from Installed. You can install the plugin again from Marketplace.</p>";
    else {
      if (adding) body += prerequisites(id);
      body += effectsTable(plan);
      if (plan.after.selected.dashboard === "enabled" && ["notes", "dashboard"].includes(id)) {
        body += `<p class="detail">${isOn("dashboard") ? "You can still open Dashboard Overview." : "Dashboard Overview will work on its own."}</p>`;
      }
      if (id === "dashboard" && !adding && isOn("notes")) body += "<p>Overview also closes. Draft and Published stay available in Notes.</p>";
      if (id === "notes" && command === "disable") body += "<p>Notes and its pages will leave the tree. Saved links to hidden pages will stop opening.</p>";
      body += journalReview(plan);
    }
  }
  let actions = button("Cancel", "close");
  if (firstStep) {
    const op = operation(state, firstStep);
    if (op) actions += button(verbs[op] + " " + nameOf(firstStep), op + ":" + firstStep, "primary");
  } else if (!blocker) actions += button(label, "confirm", adding ? "primary" : "danger", approval);
  return { body, actions };
}
