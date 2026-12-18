// Local examples only. Each selection belongs to Atlas. Nothing here talks to a stand.
const root = "/w/atlas";
const settings = root + "/core/settings/plugins";
const market = settings + "?tab=market";
const overview = root + "/dashboard";
const notes = root + "/notes";
const itemPage = key => overview + "/items/" + key;
const items = { "r-17": "Release checklist", "p-29": "Project plan" };
const first = itemPage("r-17");
const scenarios = [
  ["Installation", [
    ["disabled", "Enable Notes", { notes: "disabled", dashboard: "enabled" }],
    ["empty", "Start with no plugins", {}],
    ["dashboardFirst", "Dashboard installed first", { dashboard: "enabled" }, market],
    ["notesFirst", "Notes installed first", { notes: "enabled" }, market],
    ["connected", "Both plugins enabled"],
    ["overview", "Dashboard alone", { dashboard: "enabled" }, overview],
    ["items", "Notes items", null, notes],
    ["item", "Attached Dashboard page", null, first],
  ]],
  ["Availability", [
    ["version", "Incompatible release"],
    ["target", "Page target missing"],
    ["approval", "Approval required · fixture"],
    ["consent", "Install with consent · fixture", null, market],
    ["renew", "Review access · fixture"],
    ["allGroups", "Three groups · fixture", null, market],
    ["required", "Install prerequisite · fixture", {}, market],
    ["queue", "Prerequisite disabled · fixture", { dashboard: "disabled" }, market],
    ["needed", "Required by another plugin · fixture"],
    ["extension", "Events extension missing", { dashboard: "enabled" }, market],
    ["cycle", "Connection cycle · fixture", { dashboard: "enabled" }, market],
    ["filtered", "Hidden consumers · fixture", null, settings + "?search=publish"],
  ]],
  ["Recovery", [
    ["stale", "Change during review"],
    ["refused", "Change refused"],
    ["failed", "Installation fails once", { notes: "enabled" }, market],
    ["retry", "Retry a failed installation", { notes: "enabled", dashboard: "failed" }],
    ["stopped", "Service stopped", null, first],
    ["lost", "Open page loses access", null, first],
    ["missing", "Unknown item", null, itemPage("unknown")],
    ["denied", "Restricted item", null, first],
    ["foreign", "Outside this organization", null, "/w/elsewhere/core/settings/plugins"],
  ]],
  ["Presentation", [
    ["member", "Member view", null, overview],
    ["past", "Earlier moment"],
    ["follow", "Following a colleague"],
    ["long", "Long names"],
    ["loading", "Loading"],
    ["noItems", "Empty Notes", null, notes],
  ]],
];
const presets = new Map(scenarios.flatMap(([, rows]) => rows.map(([id, , selected, path]) => [id, {
  selected: selected || { notes: "enabled", dashboard: "enabled" }, path: path || settings,
}])));

// The walkthrough models the visible release metadata and the current organization's installation separately.
const hostVersion = "4.25.0";
const initialInstall = { by: "Alex Morgan", date: "17 Dec 2026, 13:45" };
function fixture(name) {
  const selected = { ...presets.get(name).selected };
  const plugins = {
    dashboard: {
      title: "Dashboard", version: "1.0.0", description: "Open an overview or see the title of a selected Notes item.",
      about: "Open Overview independently or check the title of a Notes item from its own Dashboard page.",
      project: "maxitor-plugin-dashboard", sections: ["Dashboard", "Overview"], tables: [],
      access: "Reads the selected item’s ID and title with your current permissions. The note text stays in Notes.",
      optional: "notes", page: "Dashboard",
    },
    notes: {
      title: "Notes", version: name === "version" ? "0.20.0" : name === "target" ? "0.22.0" : "0.21.0",
      description: "Organize notes by item, work on drafts and publish revisions.", events: true,
      about: "Draft notes on an item, publish a revision for your team and compare earlier versions.",
      project: "maxitor-plugin-template", sections: ["Notes", "Item", "Draft and Published"],
      tables: ["item", "note", "revision", "note_change", "accepted_invitation_counts"],
      digest: ["version", "target", "cycle"].includes(name) ? null : "d9bf9a6d458afbe6b8693331a9f4ac76c4726bc8898e85f1757a458f91a8be0b",
      access: "Your draft is private. Organization members can read published revisions.",
      subscription: { writer: "Maxitor", event: "InvitationAcceptedEvent", channel: "business", level: "info",
        receiver: "/events/invitation-accepted", purpose: "Counts accepted invitations in this organization." },
    },
  };
  if (["allGroups", "required", "queue", "needed", "filtered", "long"].includes(name)) {
    plugins.report = {
      title: name === "long" ? "International operations and release readiness reporting for regional coordinators" : "Weekly report",
      description: "Bring together the weekly activity of your organization.", version: "1.0.0",
      about: "Review weekly activity across the organization and open a report for an individual Notes item.",
      project: "weekly-report", sections: ["Weekly report"], tables: null,
      access: "Item reports use the current member’s access to Notes.",
      required: name === "filtered" ? null : "dashboard", events: true, optional: "notes", page: "Weekly report",
    };
    if (["needed", "filtered", "long"].includes(name)) selected.report = "enabled";
  }
  if (["consent", "approval", "renew"].includes(name)) {
    // The journal is a consumer in this example. No request delegates access to a journal.
    plugins.journal = {
      title: "Event Log", version: "1.3.0", optional: "notes", events: true, protected: true,
      description: "Review new organization events from the core and enabled plugins.",
      about: "See when an event occurred, which plugin sent it and what changed.",
      project: "maxitor-plugin-event-log", sections: ["Event Log"], schemaPrefix: "event_log",
      tables: ["event_log_entries"], digest: "64845837b8192d56484916ff8e313e52ae9f9161c7f791305c64154da48d700c",
    };
    if (name !== "consent") selected.journal = "enabled";
  }
  if (name === "cycle") plugins.notes.required = "dashboard";
  const titles = name === "noItems" ? {} : { ...items };
  if (name === "long") titles["r-17"] = "Release checklist for integration partners, customer support and international operations · December";
  if (name === "denied") delete titles["r-17"];
  return {
    installs: Object.fromEntries(Object.keys(selected).filter(id => ["enabled", "disabled"].includes(selected[id]))
      .map(id => [id, initialInstall])),
    name, plugins, selected, titles, grant: name === "renew", events: name !== "extension",
    admin: name !== "member", past: name === "past", follow: name === "follow",
    pending: ["stale", "failed", "refused", "stopped", "lost", "loading"].includes(name),
  };
}

function connection(state, consumer) {
  const plugin = state.plugins[consumer];
  const provider = plugin.optional;
  const selected = state.selected;
  let reason = "Connected";
  if (selected[consumer] !== "enabled") reason = "Inactive consumer";
  else if (selected[provider] === "disabled") reason = "Disabled";
  else if (selected[provider] === "installing") reason = "Installing";
  else if (selected[provider] === "failed") reason = "Installation failed";
  else if (selected[provider] !== "enabled") reason = "Not installed";
  else if (state.name === "version") reason = "Incompatible version";
  else if (plugin.protected && !state.grant) reason = "Approval required";
  const active = reason === "Connected";
  const missing = active && state.name === "target";
  const page = !plugin.page ? null : missing ? "Target missing" : active ? "Visible" : "Hidden";
  return { consumer, provider, reason, active, page };
}

// Review the entire selection, including plugins outside the filtered result.
function relationships(state, id) {
  return Object.keys(state.plugins).filter(key => {
    const provider = state.plugins[key].optional;
    return provider && (id === key || (id === provider && state.selected[key]));
  });
}

const verbs = { install: "Install", enable: "Enable", disable: "Disable", retry: "Retry",
  drop: "Drop", grant: "Grant journal access", renew: "Renew access", revoke: "Revoke access" };
function operation(state, id) {
  if (state.plugins[id].protected && state.selected[id] === "enabled") return state.grant ? "renew" : "grant";
  return { enabled: "disable", disabled: "enable", failed: "retry", installing: null }[state.selected[id]] ?? (state.selected[id] ? null : "install");
}

function review(state, id, command) {
  const plugin = state.plugins[id];
  const approval = plugin.protected && !["disable", "revoke", "drop"].includes(command);
  const adding = !["disable", "drop", "revoke"].includes(command);
  const after = { ...state, selected: { ...state.selected } };
  if (command === "drop") delete after.selected[id];
  else if (command === "disable") after.selected[id] = "disabled";
  else if (adding) after.selected[id] = "enabled";
  if (plugin.protected) after.grant = approval;
  const neededBy = Object.keys(state.plugins).filter(key =>
    state.plugins[key].required === id && state.selected[key] === "enabled");
  const prerequisite = plugin.required;
  const queue = ["install", "retry"].includes(command);
  let blocker, firstStep, caution;
  if (command === "disable" && neededBy.length) {
    blocker = "Required by " + neededBy.map(key => state.plugins[key].title).join(", ") + ". Disable dependent plugins first.";
  } else if (adding && plugin.events && !state.events) {
    blocker = "The Events extension is missing. Ask the operator to activate a compatible version.";
  } else if (adding && prerequisite && state.selected[prerequisite] !== "enabled") {
    const name = state.plugins[prerequisite].title;
    if (queue && state.selected[prerequisite] === "disabled") {
      caution = "You can queue this installation. Activation will fail if " + name + " is still disabled when installation finishes.";
    } else {
      blocker = "This plugin requires " + name + " first.";
      firstStep = prerequisite;
    }
  } else if (adding && state.name === "cycle" && after.selected.notes === "enabled" && after.selected.dashboard === "enabled") {
    blocker = "Dependency cycle. Dashboard uses Notes, which requires Dashboard. Choose a release without this cycle.";
  }
  const effects = relationships(state, id).map(key => ({
    before: connection(state, key), after: connection(after, key),
  }));
  return { id, command, approval, after, adding, effects, blocker, firstStep, caution, queue };
}
