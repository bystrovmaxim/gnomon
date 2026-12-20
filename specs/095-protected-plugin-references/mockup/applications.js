// The private consumers have independent fields and share a single link editor.
"use strict";
const sources = {
  task: {name: "Tasks", id: "Task 42", title: "Prepare the launch review", text: "Check release criteria and agree on a support plan with the team.",
    caption: "Due 22 Dec", slots: ["Review brief", "Support plan"]},
  project: {name: "Projects", id: "Project 15", title: "December launch", text: "Coordinate release readiness for the Atlas workspace.",
    caption: "Release 4.27", slots: ["Project brief"]},
  calendar: {name: "Calendar", id: "Meeting 9", title: "Launch review", text: "Review support coverage and confirm who can approve the release.",
    caption: "22 Dec · 10:00–10:45", slots: ["Supporting note", "Related task"]},
};
const targets = {
  7: {title: "Launch checklist", author: "Anna Morozova", body: "Before the rollout, confirm a support owner for each team. Review the final checklist at 10:00."},
  8: {title: "Support rota", author: "Leo Chen", body: "Leo is on call until noon. Anna takes over for the afternoon shift."},
  9: {title: "Review agenda", author: "Mia James", body: "Start with customer feedback, then review the release criteria and assign next steps."},
  42: {title: sources.task.title, author: "Anna Morozova"},
};
function sourceVisible(key) {
  return !data.disabled.has(key) && !(key === "project" && data.hidden) && !(key === "task" && data.unknown);
}
function seedSource(next) {
  if (Object.hasOwn(sources, next)) data.source = next;
  for (const [key, {title, text}] of Object.entries(sources)) data.drafts[key] = {title, text};
  if (next === "empty") data.links.task = [null, null];
  if (next.startsWith("pick")) data.links.task[0] = null;
  if (next === "pick-empty") data.search = "Q1 budget";
  if (next === "duplicate") data.links.task[1] = 7;
  if (next === "offline") data.drafts.task.text = "Confirm the support plan with Leo before the review.";
  data.offline = next === "offline" || next === "releasing";
  data.deferred = [];
  if (next === "releasing") {
    data.links.task[0] = null;
    data.deferred.push(7);
  }
  if (next === "denied") data.noteAccess = false;
  data.pending = next === "pending";
  if (next === "stale" || next === "restored") data.links.task[0] = 9;
  if (next === "long") data.drafts.task.title = "Coordinate release readiness across all Atlas workspaces in Europe and North America";
  data.choice = 9;
}
function sourceFeedback() {
  const retry = button("Check again", "reconnect", "link");
  switch (scene) {
    case "offline": return notice("Notes is offline", "Your edits and original link are intact. Choose a new note when Notes is back.", "warn", retry);
    case "releasing": return notice("Link removed from this task", "Notes is offline. The note stays protected until Notes confirms the removal.", "info", retry);
    case "pending": return notice("Checking whether your link was saved", "Keep working on the task. We’ll check this change before you can edit the link again.", "info", button("Check status", "check-save", "link"));
    case "restored": return notice("Link confirmed", "The review brief now points to Review agenda.", "ok");
    case "stale": return notice("Leo changed the review brief", "Your edits are still here. Review the current link before replacing it.", "warn", button("Review current link", "current", "link"));
    case "denied": return notice("This note is unavailable", "You can still remove the link from the task.", "warn");
    case "follow": return notice("Following Leo Chen", "You can view this task. Stop following to make changes.", "info", button("Stop following", "nav-task", "link"));
    default: return data.message ? notice(data.message, "", "ok") : "";
  }
}
function targetLabel(id) {
  const entry = targets[id];
  if (id === 42 && !sourceVisible("task")) return "Linked task";
  if (id !== 42 && (!data.noteAccess || data.disabled.has("notes"))) return "Linked note";
  if (id === 7 && scene === "long") return "Release readiness checklist for the international account migration and regional support handover";
  return entry.title;
}
function sourceSlot(label, index) {
  const id = data.links[data.source][index];
  const task = data.source === "calendar" && index === 1;
  const kind = task ? "task" : "note";
  const waiting = data.pending && data.source === "task" && index === 0;
  const readable = task ? sourceVisible("task") : data.noteAccess && !data.disabled.has("notes");
  const offline = !readable || (!task && data.offline);
  const locked = scene === "follow" || waiting;
  const actions = (title, name, disabled = false, icon = "") => button(icon + title, name + "-" + index, "secondary", locked || disabled, `aria-label="${title} · ${label}"`);
  const name = waiting ? "Checking the saved link…" : !id ? "No " + kind + " linked" : readable ? esc(targetLabel(id)) : "Linked " + kind;
  const open = id && !offline && !locked;
  return `<div class="ref-slot">
    <span class="ref-symbol">${I.note}</span>
    <div class="ref-value"><span class="ref-label">${label}${id && !waiting && readable ? " · " + (task ? "Task " : "Note ") + id : ""}</span>
      ${open ? button(name, "open-" + index, "link") : `<span class="ref-muted">${name}</span>`}</div>
    ${id ? row(actions("Replace", "pick", offline), actions("Remove", "remove")) :
      row(actions("Link " + kind, "pick", offline, UI.plus))}</div>`;
}

function sourceView() {
  const item = sources[data.source], form = data.drafts[data.source];
  const readOnly = scene === "follow" ? "readonly" : "";
  const body = `<section class="ref-scroll"><article class="mx-card ref-editor">
    <header class="ref-head"><span>${item.id}</span><span>${item.caption}</span></header>
    <h1 id="title" tabindex="-1">${esc(form.title || item.title)}</h1>
    <div class="ref-author">${disk("teal", "AM", "Anna Morozova")} Anna Morozova</div>
    <label class="ref-field">Description<textarea rows="3" data-draft="text" ${readOnly}>${esc(form.text)}</textarea></label>
    <div class="ref-heading"><h2>${data.source === "task" ? "Attachments" : "Links"}</h2></div>
    ${sourceFeedback()}
    ${item.slots.map(sourceSlot).join("")}
    <footer class="ref-footer"><span>${scene === "follow" ? "Read only" : "Link changes save separately."}</span>
    ${button("Save description", "save-text", "primary", !!readOnly)}</footer>
  </article></section>`;
  const selecting = scene.startsWith("pick"), removing = scene === "remove";
  const slot = item.slots[data.slot], id = data.links[data.source][data.slot];
  const kind = data.source === "calendar" && data.slot === 1 ? "task" : "note";
  const backToSource = () => show(data.origin || data.source, `[data-act="${removing ? "remove" : "pick"}-${data.slot}"]`);
  if (selecting) {
    const waiting = scene === "pick-loading", failed = scene === "pick-error";
    const results = waiting ? notice("Loading published notes…", "", "info", button("Refresh", "reload", "link")) :
      failed ? notice("Couldn’t load notes", "Your current link is unchanged.", "warn", button("Try again", "reload", "link")) :
      targetList(kind);
    return {body, close: backToSource, focus: waiting || failed ? "#heading" : "#find-note",
      dialog: `${heading((id ? "Replace " : "Link ") + kind)}
        <p class="ref-muted">${item.id} · ${slot}</p>
        <label class="ref-find">${UI.search}<input id="find-note" aria-label="Search available ${kind}s" value="${esc(data.search)}" placeholder="Search ${kind === "task" ? "tasks" : "published notes"}" ${waiting || failed ? "disabled" : ""}></label>
        ${results}${row(button("Cancel", "close"))}`};
  }
  if (scene === "replace" || removing) {
    const removingText = scene === "remove" ? `Only this link will be removed. The ${kind} stays in ${kind === "task" ? "Tasks" : "Notes"}.` :
      `The current link stays in place until the new one is saved.`;
    const value = (title, value) => `<div class="ref-change"><span class="ref-label">${title}</span><strong>${esc(targetLabel(value))}</strong></div>`;
    return {body, close: backToSource, dialog: `${heading(removing ? "Remove link?" : "Replace link?")}
      <p class="ref-muted">${item.id} · ${slot}</p>
      <div class="ref-box">${value(removing ? "Remove" : "Current", id)}${removing ? "" : value("New", data.choice)}</div>
      <p>${removingText}</p>${row(button("Cancel", "close"), button(removing ? "Remove link" : "Replace link", "apply-link", removing ? "danger" : "primary"))}`};
  }
  return {body};
}

function targetList(kind) {
  const old = data.links[data.source][data.slot];
  const ids = kind === "task" ? [42] : [7, 8, 9].filter(id => !data.removed || id !== 7);
  return `<div id="target-list">${ids.map(id => {
    const visible = targetLabel(id).toLowerCase().includes(data.search.toLowerCase());
    return `<button type="button" class="ref-option" data-act="select-${id}" ${visible ? "" : "hidden"} ${old === id ? "disabled" : ""}>
      ${I.note}<span class="ref-value"><strong>${esc(targetLabel(id))}</strong><span class="ref-muted">${kind === "task" ? "Task" : "Published note"} ${id} · ${targets[id].author}</span></span>
      ${old === id ? "Current" : UI.left}</button>`;
  }).join("")}</div>
    <div id="none" class="ref-empty" role="status" ${scene === "pick-empty" ? "" : "hidden"}>No results. Try another search.</div>`;
}
function filterTargets() {
  const options = [...doc.querySelectorAll(".ref-option")];
  for (const option of options) option.hidden = !option.textContent.toLowerCase().includes(data.search.toLowerCase().trim());
  find("#none").hidden = options.some(option => !option.hidden);
}
function sourceAction(act) {
  const [kind, index] = act.split("-");
  if (act === "save-text") {
    data.message = "Description saved";
    if (["offline", "releasing", "pending", "stale"].includes(scene)) {
      find('[data-act="save-text"]').textContent = "Saved";
    } else show(data.source);
  } else if (act === "reload") {
    data.search = "";
    show("pick");
  } else if (act === "current") show("task", '[data-act="open-0"]');
  else if (act === "reconnect") {
    data.message = scene === "releasing" ? "Notes confirmed the removal" : "Notes is available. Your original link is unchanged.";
    data.deferred = [];
    data.offline = false;
    show(data.source);
  } else if (act === "check-save") {
    data.pending = false;
    data.links.task[0] = 9;
    show("restored");
  } else if (kind === "open") {
    const id = data.links[data.source][index];
    data.back = data.source;
    if (id === 42) return activate("nav-task");
    data.target = id;
    data.history = false;
    show("published");
  } else if (kind === "pick" || kind === "remove") {
    data.slot = Number(index);
    data.origin = scene;
    data.search = "";
    show(kind);
  } else if (kind === "select") {
    data.choice = Number(index);
    if (data.links[data.source][data.slot]) show("replace");
    else applyLink(data.choice);
  } else if (act === "apply-link") applyLink(scene === "remove" ? null : data.choice);
}
function applyLink(value) {
  const previous = data.links[data.source][data.slot];
  data.links[data.source][data.slot] = value;
  if (previous !== 42 && (data.offline || !data.noteAccess || data.disabled.has("notes"))) {
    data.deferred.push(previous);
    if (data.offline && data.source === "task") return show("releasing");
    data.message = "Link removed. Protection stays until Notes confirms.";
    return show(data.source);
  }
  data.message = value ? "Link saved" : "Link removed";
  show(data.pending && data.source === "task" ? "pending" : data.source,
    `[data-act="${value ? "open" : "pick"}-${data.slot}"]`);
}
