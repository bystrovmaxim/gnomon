"use strict";
const extraNote = "Mia will send the release summary to the support team.";
const inspections = ["details", "restricted", "unavailable"];
function seedNotes(next) {
  data.history = next === "history" || next.startsWith("rollback") && next !== "rollback-ok";
  data.keep = next === "corrected";
  data.published = next === "success";
  data.rolled = next === "rollback-ok";
  data.removed = data.rolled || data.published;
  data.blocked = ["blocked", "rollback-blocked", ...inspections].includes(next);
  data.hidden = next === "restricted" || next === "unavailable";
  data.unknown = next === "unavailable";
  if (["ready", "rollback-ready", "success", "rollback-ok"].includes(next)) {
    data.links.task[0] = null;
    data.links.project[0] = null;
  }
  if (next !== "published") data.target = null;
}
function draftView() {
  return inGroup(1) && !data.history && !["published", "success", "rollback-ok"].includes(scene);
}
function revision() {
  return data.history ? 11 : data.rolled || data.published ? 13 : 12;
}
function noteCard(id, change = "") {
  const writer = id === 7 ? ["Anna Morozova", "teal", "AM"] : id === 8 ? ["Leo Chen", "blue", "LC"] : ["Mia James", "violet", "MJ"];
  const title = id ? targets[id].title : "Release summary";
  const content = id ? targets[id].body : extraNote;
  const selected = data.target === id && !draftView() && !data.history;
  return `<article class="mx-card nt-card${change ? " nt-state-" + change : ""}${selected ? " fresh" : ""}"
      data-room-anchor="note:${id || 10}" tabindex="-1" aria-label="${title}">
    <div class="mx-card-head"><span class="nt-writer">${disk(writer[1], writer[2], writer[0])}
      <span class="nt-who"><b>${writer[0]}</b><span>${data.history ? "17" : "20"} Dec, 09:30</span></span></span>
      ${change ? `<span class="nt-kind ${change}">${change === "new" ? "New" : "Deleted"}</span>` : ""}</div>
    <strong>${title}</strong>
    <div class="nt-body${change === "deleted" ? " nt-gone" : ""}">${content}</div>
    ${change === "deleted" ? row(button("Keep note", "keep-note", "link")) : ""}
  </article>`;
}
function notesPage() {
  const draft = draftView(), past = data.history;
  const primary = draft ? button("Publish draft", "publish", "primary", data.published) :
    past ? button("Roll back to v11", "rollback") : button("Open draft", "nav-draft");
  const title = draft ? "Your draft" : past ? "Release preparation" :
    data.published || data.rolled ? esc((data.rolled ? data.rollback : data.publication).subject) : "December launch";
  const info = draft ? "Only you can see these changes." :
    past ? "Published 17 Dec, 14:00" : "Published by Anna Morozova";
  const message = scene === "success" ? notice("Published as v13", "Your draft is now empty.", "ok") :
    scene === "rollback-ok" ? notice("Rolled back to v11", "The restored notes are published as v13. Previous revisions remain in history.", "ok") :
    scene === "corrected" ? notice("The linked note will stay published", "You can publish your other change.", "ok") :
    scene === "ready" ? notice("The final link was removed", "Review and publish your draft when you’re ready. Nothing was deleted automatically.") : "";
  const body = draft ? data.published ? `<div class="mx-card ref-empty">Your draft is empty.</div>` :
    `${data.keep || data.removed ? "" : noteCard(7, "deleted")}${noteCard(0, "new")}` :
    `${noteCard(8)}${data.removed || past ? "" : noteCard(7)}${noteCard(9)}${data.published ? noteCard(0) : ""}`;
  return `<section class="ref-scroll"><div class="ref-notes">
    <header class="mx-card nt-revision"><div class="nt-head"><span class="nt-ref${draft ? " dr" : ""}">${draft ? "Draft" : "v" + revision()}</span>
      <b tabindex="-1" id="title">${title}</b><span>${info}</span>${primary}</div></header>
    ${message}<div class="mx-cards nt-grid">${body}</div>
    ${scene === "published" && data.target ? row(button(UI.left + " Back to " + sources[data.back].name, "return-source")) : ""}
    </div></section>`;
}
function protections() {
  const uses = [];
  for (const [key, links] of Object.entries(data.links)) {
    links.forEach((id, index) => {
      if (id === 7) uses.push([key, index]);
    });
  }
  if (data.deferred.includes(7)) uses.push(["unverified", 0]);
  return uses;
}
function blockersView() {
  const sourcesShown = protections().filter(([key]) =>
    key !== "unverified" && !data.unknown && sourceVisible(key));
  const list = sourcesShown.map(([key, index]) => {
    const item = sources[key];
    return `<li><span class="ref-symbol">${I.note}</span><div class="ref-value"><strong>${esc(data.drafts[key].title)}</strong>
      <span class="ref-muted">${item.id} · ${item.slots[index]}</span></div></li>`;
  }).join("");
  return `${heading("Where this note is used")}<div class="ref-caption">December launch · Launch checklist</div>
    ${list ? `<ul class="ref-details">${list}</ul><p class="ref-muted">Only links you have permission to view appear here.</p>` :
      notice("This note is still in use", "Link details are unavailable. The note stays published.")}
    ${row(button("Back to " + (data.history ? "rollback" : "draft"), "close", "primary"))}`;
}
function publicationForm() {
  const past = data.history, blocked = data.blocked;
  const form = past ? data.rollback : data.publication;
  const error = blocked ? `<div id="refusal" tabindex="-1">${notice("This note is still in use.",
    past ? "Rolling back would remove Launch checklist. The current revision and your draft are unchanged." :
    "Launch checklist must stay published. All changes are still in your draft.", "warn",
    button("View links", "inspect", "link"))}</div>` : "";
  const removed = (past || !data.keep) && !data.removed;
  const changes = `<div class="nt-list">
    ${removed ? '<div><span class="nt-kind deleted">Deleted</span><span>Launch checklist</span></div>' : ""}
    ${past ? "" : '<div><span class="nt-kind new">New</span><span>Release summary</span></div>'}</div>`;
  const conflict = scene === "conflict" ? `<div class="nt-conflict">
    <b>Another editor updated Launch checklist.</b>
    <div class="nt-side">Leo changed the meeting time to 10:00. Your draft removes the note.</div>
    ${row(button("Keep Leo’s edit", "keep-note"), button("Overwrite", "overwrite"))}</div>` : "";
  const actions = scene === "conflict" ? button("Back to draft", "close") :
    button("Cancel", "close") + (blocked && !past ? button("Keep note", "keep-note") : "") +
    button(blocked ? "Try again" : past ? "Roll back to v11" : "Publish v13", "submit", past ? "danger" : "primary",
      !form.subject.trim() || !form.comment.trim());
  return `${heading(past ? "Roll back to v11?" : "Publish your draft as v13")}
    ${error || conflict || `<p class="ref-muted">${past ? "This creates a new revision with the notes from v11. Earlier revisions stay in history." :
      "Everyone in Atlas will see these changes together."}</p>`}
    <label>Title<input id="subject" data-value="subject" value="${esc(form.subject)}"></label>
    <label>Comment<textarea data-value="comment" rows="2">${esc(form.comment)}</textarea></label>
    ${past ? "" : `<label>Release, if any<input data-value="release" value="${esc(form.release || "")}" placeholder="2026.12"></label>`}
    ${changes}<div class="ref-buttons">${actions}</div>`;
}
function notesView() {
  const body = notesPage();
  if (inspections.includes(scene)) {
    return {body, dialog: blockersView(), close: () => show(data.history ? "rollback-blocked" : "blocked", '[data-act="inspect"]')};
  }
  if (["publish", "blocked", "rollback", "rollback-blocked", "rollback-ready", "conflict"].includes(scene)) {
    return {body, dialog: publicationForm(), focus: data.blocked ? "#refusal" : "#heading",
      close: () => {
        data.blocked = false;
        show(data.history ? "history" : "draft", data.history ? '[data-act="rollback"]' : '[data-act="publish"]');
      }};
  }
  return {body, focus: scene === "published" && data.target ? `[data-room-anchor="note:${data.target}"]` : "#title"};
}
function notesAction(act) {
  if (act === "publish" || act === "rollback") {
    data.blocked = false;
    show(act);
  } else if (act === "keep-note") {
    data.keep = true;
    data.blocked = false;
    show("corrected", '[data-act="publish"]');
  } else if (act === "submit" || act === "overwrite") {
    data.blocked = !data.removed && (data.history || !data.keep) && protections().length > 0;
    if (data.blocked) return show(data.history ? "rollback-blocked" : "blocked");
    data.rolled = data.history;
    data.published = !data.history;
    data.removed = data.history || !data.keep;
    data.target = null;
    data.history = false;
    show(data.rolled ? "rollback-ok" : "success");
  } else if (act === "inspect") {
    show(data.unknown ? "unavailable" : data.hidden ? "restricted" : "details");
  } else if (act === "return-source") activate("nav-" + data.back);
}
