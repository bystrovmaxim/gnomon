"use client";

import { useEffect, useMemo, useRef, useState, useSyncExternalStore, type ReactNode } from "react";
import {
  Button, Card, ChangeStepper, DataTable, Dialog, DiffCard, EmptyState, Icon, LIST_WIDTH, MaxitorCanvas, listHeight,
  PanelPage, PersonDisk, StatusIcon, VersionsBetween, changeFilterRows, countsOf, inRange, nextChange,
  numberIn, openDatePicker, openDateRangePicker, readRange, useCounts, useMoment, usePanelQuery, usePanelRouter,
  type BarSection, type Change, type ChangeEntry, type FilterSection, type IconName, type Layers, type Query,
} from "@maxitor/panel";
import "./pageExamples.css";
import { filterOn } from "@maxitor/panel/address";
import { changeStepOfKey } from "@maxitor/panel/keys";
import { FormMirror, reflectPanelFocus, watchGroupPointers } from "@maxitor/panel/windows";
import { PHONE_MEDIA } from "@maxitor/tokens";

import { svgDataUriForInterchangeDomainLegend } from "gnomon-graph-viewer/source/lib/icons/graph_node_disk_icons.ts";
import { boundDate, dayLabel, rangeSummary } from "../../../../../maxitor-panel/src/pickers/dates";
import { initials, paletteOf } from "../../../../../maxitor-plugin-template/web/app/[org]/items/[item_id]/people";
import { stateRows, visibleChanges, type Change as DraftChange } from "../../../../../maxitor-plugin-template/web/app/[org]/notes/draft";
import { Alert, Marking, StateDisk } from "../../../../../maxitor-plugin-template/web/app/[org]/notes/marking";
import { CARD_WIDTH, CARD_ROW, cardsBounds } from "../../../../../maxitor-plugin-template/web/app/[org]/notes/notes";
import { Bring, Writer } from "../../../../../maxitor-plugin-template/web/app/[org]/notes/parts";
import { HEAD, RevisionCard, type PublishedNote } from "../../../../../maxitor-plugin-template/web/app/[org]/notes/revision";
import "../../../../../maxitor-plugin-template/web/app/notes.css";

import type { ExampleProps } from "./scenarios";

type Note = PublishedNote & { domain: string; minutes: number; status: Change | "unchanged" };

const earlierText = "Keep the first handbook revision at the bottom of the list.";
const subjects = [
  ["Mina Park", "Publishing", "Keep the latest handbook revision at the top of the list."],
  ["Sam Rivera", "Access", "Invite the new editors to the review on Friday."],
  ["Lee", "Publishing", "Add a link to the release notes in the welcome message."],
  ["Ari Bell", "Access", "Send the old invitation link to the whole team."],
  ["Rita Chen", "Publishing", "Ask the copy editor to check each example."],
  ["Kai Stone", "Access", "Remove expired guest links."],
  ["Ama King", "Publishing", "Check the captions in the mobile guide."],
  ["Louis Tran", "Access", "Confirm who can review a draft."],
  ["Jules Ross", "Publishing", "Set a publication date for the revised guide."],
  ["Ali Cruz", "Access", "Record the last sign-in on the members page."],
];

function sample(index: number, long = false): Note {
  const [name, domain, body] = subjects[index % subjects.length];
  const day = "2026-04-" + String(28 - index % 28).padStart(2, "0");
  return {
    id: "note:" + index, writer_id: "writer-" + (index % subjects.length),
    writer_name: long && !index ? "Mina Park de la Cruz Richardson" : name,
    body: long && !index ? body + "\n\nSee HandbookRevisionForAllInternationalPublishingTeamsAndExternalContributors." : body,
    written: day, updated_at: day + "T10:00:00Z", since: "v3", domain, minutes: index + 2,
    status: (["changed", "added", "unchanged", "removed"] as const)[index % 4],
  };
}

function colourOf(id: string, key: string) {
  return id === "panel.person" && key === "writer-2" ? undefined : paletteOf(key);
}

function sections(id: string, rows: Note[], compare: boolean, colours: CSSStyleDeclaration | null): FilterSection[] {
  const by = new Map(rows.map(row => [row.writer_id, row.writer_name]));
  const authors: FilterSection = {
    title: "Authors", param: "author", search: "Find an author", paints: compare || id === "panel.paint",
    rows: Array.from(by, ([key, label]) => ({ key, label, colour: colourOf(id, key), mark: initials(label) })),
  };
  const written: FilterSection = { kind: "range", title: "Written", param: "written", unit: "date",
    presets: [{ label: "April review", from: "2026-04-25", to: "2026-04-28" }] };
  const changed: FilterSection = { ...written, title: "Last change", param: "changed" };
  const text: FilterSection = { kind: "text", title: "Note text", param: "text", placeholder: "Find a note" };
  const minutes: FilterSection = { kind: "range", title: "Minutes", param: "minutes", unit: "number" };
  const domains: FilterSection = {
    title: "Domains", param: "domain", paints: id === "panel.paint",
    rows: ["Publishing", "Access", "Billing"].map((key, index) => {
      const colour = ["violet", "teal", "grey"][index];
      const fill = colours?.getPropertyValue("--mx-palette-" + colour).trim();
      return { key, label: key, colour, absent: index === 2, iconSrc: index < 2 && fill ? svgDataUriForInterchangeDomainLegend(fill) : undefined };
    }),
  };
  if (compare) return [{ title: "Changes", param: "change", rows: changeFilterRows(rows.map(row => row.status)), paints: true }, authors, written, changed];
  switch (id) {
    case "panel.text-filter": return [text, authors];
    case "panel.number-filter": return [minutes, authors];
    case "panel.date-filter": case "panel.overlays": return [written, changed, authors];
    case "panel.paint": case "panel.domain": return [domains, authors];
    case "panel.choice-filter": case "panel.person": case "panel.table": return rows.length ? [authors] : [];
    case "panel.filters": case "panel.page": case "panel.list": return [authors, written, changed, text, minutes];
    default: return [];
  }
}

function Calendar({ entry, state }: ExampleProps) {
  const single = entry === "panel.date";
  const [day, setDay] = useState("2026-04-28");
  const [span, setSpan] = useState(entry === "panel.calendar" ? { from: "now-7d", to: "now" } : { from: "2026-04-25", to: "2026-04-28" });
  const control = useRef<HTMLDivElement>(null);
  const pick = async (anchor: HTMLElement) => {
    const limits = { anchor, min: "2026-04-04", max: "now" };
    if (single) {
      const result = await openDatePicker({ ...limits, value: day, presets: [{ label: "First publication", from: "2026-04-04" }] });
      if (result !== null) setDay(result);
    } else {
      const result = await openDateRangePicker({ ...limits, value: span, presets: [{ label: "April review", from: "2026-04-25", to: "2026-04-28" }] });
      if (result) setSpan(result);
    }
    anchor.focus();
  };
  useEffect(() => {
    if (state === "dialog" && !document.querySelector(".mx-cal-host")) control.current?.querySelector("button")?.click();
  }, [state]);
  return <PanelPage title="Handbook">
    <Scene label="Handbook">
      <Card head={<b>{single ? "Publication date" : "Review period"}</b>}>
        <div ref={control} className="nt-reference-actions" style={{ justifyContent: "flex-start", alignItems: "center" }}>
          <Button onClick={event => void pick(event.currentTarget)}>{single ? "Choose date" : "Choose dates"}</Button>
          <span role="status">{single ? day ? boundDate(day, false) : "No date" : rangeSummary(span)}</span>
        </div>
      </Card>
    </Scene>
  </PanelPage>;
}

function Result({ state }: { state: string }) {
  const [phase, setPhase] = useState(state);
  useEffect(() => {
    if (phase !== "retry") return;
    const timer = window.setTimeout(() => setPhase("ready"), 700);
    return () => clearTimeout(timer);
  }, [phase]);
  return <PanelPage title="Published">
    <Scene label="Published">
      {phase === "ready" ? <Card head={<b>Handbook</b>}>{sample(0).body}</Card>
        : phase === "loading" || phase === "retry" ? <EmptyState title="Reading notes…" />
        : phase === "error" ? <EmptyState title="Could not load notes"><Button onClick={() => setPhase("retry")}>Retry</Button></EmptyState>
        : phase === "denied" ? <EmptyState title="Access denied">Only editors can open this draft.</EmptyState>
        : phase === "readonly" ? <EmptyState title="Read only">There were no published notes at this moment.</EmptyState>
        : phase === "empty" ? <EmptyState title="Nothing to show">The filters hide every note.<p><Button onClick={() => setPhase("ready")}>Clear filters</Button></p></EmptyState>
        : <EmptyState title="No notes yet">Publish a draft to share it with the team.</EmptyState>}
    </Scene>
  </PanelPage>;
}

function Editor({ value, onSave, onClose, long }: { value?: string; onSave: (body: string) => void; onClose: () => void; long?: boolean }) {
  const [body, setBody] = useState(value ?? "");
  return <Dialog title={value ? "Edit note" : "New note"} onClose={onClose}>
    <label>Note<textarea rows={5} autoFocus value={body} onChange={event => setBody(event.target.value)} /></label>
    {long && <div className="nt-list">
      <b>Other notes in this draft</b>
      {subjects.map(([name, , text]) => <p key={name}><b>{name}</b><br />{text}</p>)}
    </div>}
    <div className="nt-reference-actions">
      <Button onClick={onClose}>Cancel</Button>
      <Button variant="primary" disabled={!body.trim()} onClick={() => onSave(body.trim())}>{value ? "Save" : "Write"}</Button>
    </div>
  </Dialog>;
}

function Actions({ entry }: ExampleProps) {
  const [body, setBody] = useState(sample(0).body);
  const [edit, setEdit] = useState(false);
  const [active, setActive] = useState<IconName>("note");
  if (entry === "panel.icon") {
    const names: IconName[] = ["cards", "table", "list", "layout-lr", "layout-tb", "close-ports", "hover-cards", "plus", "domain", "event", "action", "note", "chevron", "dot"];
    return <PanelPage title="Icons">
      <Scene label="Icons">
        <Card head={<b>Page icons</b>}>
          <div style={{ display: "flex", flexWrap: "wrap", gap: "var(--mx-space-3)" }}>
            {names.map(name => <Button key={name} onClick={() => setActive(name)} variant={name === active ? "primary" : "secondary"} aria-pressed={name === active}>
              <Icon name={name} />{name}
            </Button>)}
          </div>
        </Card>
      </Scene>
    </PanelPage>;
  }
  return <PanelPage title="Note actions">
    <Scene label="Note actions">
      <Card head={<b>Draft</b>}>
        <p>{body || "Note removed from the draft."}</p>
        <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: "var(--mx-space-4)" }}>
          <Button variant="primary" disabled={!body} onClick={() => setEdit(true)}>Edit</Button>
          <Button variant="danger" disabled={!body} onClick={() => setBody("")}>Delete</Button>
          <Button disabled={body === sample(0).body} onClick={() => setBody(sample(0).body)}>Restore</Button>
          <Button variant="link" onClick={() => setEdit(true)}>{body ? "Open note" : "Write a note"}</Button>
          <Button variant="icon" aria-label="New note" disabled={!!body} onClick={() => setEdit(true)}><Icon name="plus" /></Button>
        </div>
      </Card>
    </Scene>
    {edit && <Editor value={body} onClose={() => setEdit(false)} onSave={text => { setBody(text); setEdit(false); }} />}
  </PanelPage>;
}

function Versions({ state }: { state: string }) {
  const history = [
    { key: "2", ref: "v2", title: "Team invitations", text: "Invitations expire after seven days." },
    { key: "3", ref: "v3", title: "Revised handbook" },
    { key: "4", ref: "v4", title: "Review process", text: state === "long" ? subjects.map(row => row[2]).join("\n") : "Two editors review each update before publication." },
  ];
  return <PanelPage title="Compare publications">
    <Scene label="Compare publications">
      <Card head={<b>Handbook</b>}>
        {state === "empty" ? "Comparing v1 and v2" : "Comparing v1 and v5"}
        <VersionsBetween items={state === "empty" ? [] : history} noun={["publication", "publications"]} />
      </Card>
    </Scene>
  </PanelPage>;
}

function Form({ state }: { state: string }) {
  const [shown, show] = useState(false);
  useEffect(() => show(state === "dialog"), [state]);
  useEffect(() => {
    if (!shown) return;
    const key = (event: KeyboardEvent) => { if (event.key === "Escape") show(false); };
    const close = (event: PointerEvent) => { if ((event.target as Element).matches(".mx-dialog-scrim")) show(false); };
    window.addEventListener("keydown", key);
    document.addEventListener("pointerdown", close);
    return () => { window.removeEventListener("keydown", key); document.removeEventListener("pointerdown", close); };
  }, [shown]);
  return <PanelPage title="Preview">
    <Scene label="Preview">
      <Card head={<b>Following Mina Park</b>}>
        <p>Preview the note in progress. Press Escape or tap outside to close.</p>
        <Button onClick={() => show(true)}>Preview note</Button>
      </Card>
    </Scene>
    {shown && <FormMirror doc={document} preview={{ kind: "dialog", title: "New note",
      fields: [{ kind: "textarea", label: "Note", value: sample(0).body }], actions: ["Cancel", "Write"] }} />}
  </PanelPage>;
}

function FilteredDraft({ back }: { back: () => void }) {
  const { state } = usePanelQuery();
  const router = usePanelRouter();
  // The only new note has already been reverted. Its row stays available.
  const changes = ([0, 1, 2, 3] as const).map((id): DraftChange => {
    const note = sample(id);
    return {
      note_id: note.id, state: id === 1 ? "deleted" : "changed",
      body: note.body, base_body: note.body, base_revision: 3,
      writer_id: note.writer_id, writer_name: note.writer_name, changed_at: note.updated_at,
      conflict: false, published_body: null, published_by_name: "", published_at: "",
    };
  });
  const visible = visibleChanges(changes, state);
  const bounds = cardsBounds(Math.max(1, visible.length));
  return <PanelPage title="Draft" filters={[{ title: "State", param: "state", rows: stateRows(changes) }]}
    actions={[{ title: "Published", onClick: () => { router.replace({ query: {} }); back(); } }]}>
    <MaxitorCanvas bounds={{ ...bounds, height: HEAD + bounds.height }} label="Draft">
      <Card className="mx-card nt-revision" head={<>
        <span className="nt-ref dr">Draft</span><b>Your draft</b><span>Based on v3</span>
        {(["changed", "deleted"] as const).map(kind => <span className="nt-count" key={kind}>
          <StateDisk state={kind} />{changes.filter(row => row.state === kind).length} {kind}
        </span>)}
      </>}>Only you can see these edits.</Card>
      <div className="mx-cards" style={{ width: bounds.width, position: "absolute", top: HEAD }}>
        {visible.length ? visible.map(note =>
          <Card key={note.note_id} className={"mx-card nt-card nt-state-" + note.state} data-room-anchor={note.note_id}
            head={<Writer id={note.writer_id} name={note.writer_name} time={dayLabel(note.changed_at)} />}>
            <div className={"nt-kind " + note.state}>{note.state}</div>
            <div className={"nt-body" + (note.state === "deleted" ? " nt-gone" : "")}>{note.body}</div>
          </Card>)
          : <EmptyState title="Nothing to show">The filter hides every change.
            <p><Button onClick={() => router.replace({ query: {} })}>Clear filters</Button></p>
          </EmptyState>}
      </div>
    </MaxitorCanvas>
  </PanelPage>;
}

function Notes({ entry, state }: ExampleProps) {
  const warning = entry === "panel.note-warning";
  const heading = entry === "panel.note-heading";
  const [dialog, setDialog] = useState(state === "dialog" ? (warning ? "review" : "menu") : "");
  const [draft, setDraft] = useState(!heading);
  const [editing, setEditing] = useState(false);
  const [decision, decide] = useState("");
  const [resolved, resolve] = useState(false);
  const [text, setText] = useState(sample(0, state === "long").body);
  const [body, setBody] = useState(text);
  const [original, showOriginal] = useState(false);
  const before = earlierText;
  const notes = [sample(0), sample(1), sample(3)];
  const bounds = cardsBounds(notes.length);
  const close = () => setDialog("");
  const edit = () => { close(); setText(body); setEditing(true); };
  const revert = () => { close(); setBody(before); };
  const editable = entry === "panel.note-tools" && state !== "readonly";
  const cards = <div className="mx-cards" style={heading ? { width: bounds.width, position: "absolute", top: HEAD } : undefined}>
    {notes.map((note, index) => {
      const kind = index === 1 ? "new" : index === 2 ? "deleted" : "changed";
      if (original && kind === "new") return null;
      const changed = draft && !original && !(index === 0 && body === before);
      return <Card key={note.id} className={"mx-card nt-card" + (changed ? " nt-state-" + kind : "")} data-room-anchor={note.id} head={<>
        <Writer id={note.writer_id} name={note.writer_name} time={dayLabel(note.written!)} />
        {editable && index === 0 && !editing && <span className="nt-tools">
          <button type="button" onClick={edit}>Edit</button>
          <button type="button" disabled={!changed} onClick={revert}>Revert</button>
          <button type="button" className="nt-more" onClick={() => setDialog("menu")}>More</button>
        </span>}
      </>}>
        {changed && <div className={"nt-kind " + kind}>{kind}</div>}
        {editing && index === 0 ? <div className="nt-edit">
          <textarea rows={4} aria-label="The note's text" autoFocus value={text} onChange={event => setText(event.target.value)} />
          <div className="nt-row">
            <button type="button" onClick={() => setEditing(false)}>Cancel</button>
            <button type="button" className="nt-primary" disabled={!text.trim()} onClick={() => { setBody(text); setEditing(false); }}>Save</button>
          </div>
        </div> : <div className="nt-body">
          {index === 0 ? !draft || original ? before : <Marking before={before} after={body} />
            : index === 2 && draft && !original ? <span className="nt-gone">{note.body}</span> : note.body}
        </div>}
      </Card>;
    })}
  </div>;
  const revision = { number: 3, ref: "v3", title: state === "long" ? "Updated handbook for reviewers, editors and guest contributors" : "Team handbook",
    comment: "", release: "2026.04", publisher_name: "Mina Park", at: "2026-04-28T10:00:00Z" };
  if (heading && draft) return <FilteredDraft back={() => setDraft(false)} />;
  const actions = entry === "panel.note-marking" ? [{ title: original ? "Show changes" : "Show original", onClick: () => showOriginal(!original) }] : [];
  return <PanelPage title="Handbook" actions={actions}>
    {heading ? <MaxitorCanvas bounds={{ ...bounds, height: bounds.height + HEAD }} label="Publication">
      <RevisionCard revision={state === "empty" ? null : revision} notes={notes}
          waiting={state === "readonly" || state === "empty" ? 0 : 4} onOpenDraft={() => setDraft(true)} empty="Nothing published yet" />
      {state !== "empty" && cards}
    </MaxitorCanvas> : <Scene label="Handbook">
      {warning && !resolved && <div className="nt-reference-notice warn" role="status">
        <Alert /><div><strong>The published note changed</strong>
          <div>Mina edited the handbook after you started your draft.</div>
          <Button variant="link" onClick={() => setDialog("review")}>Review changes</Button>
        </div>
      </div>}
      {cards}
    </Scene>}
    {dialog === "menu" && <Dialog title="Change actions" onClose={close}>
      <Button onClick={edit}>Edit</Button><Button disabled={body === before} onClick={revert}>Revert</Button><Button onClick={close}>Cancel</Button>
    </Dialog>}
    {dialog === "review" && <Dialog title="Resolve changes" onClose={close}>
      <div className="nt-side"><i>Published by Mina</i>{before}</div>
      <div className="nt-side"><i>Your draft</i><Marking before={before} after={body} /></div>
      <div className="nt-choice">
        {["Overwrite with mine", "Give up mine"].map(label => <button type="button" key={label} aria-pressed={decision === label}
          className={decision === label ? "on" : ""} onClick={() => decide(label)}>{label}</button>)}
      </div>
      <div className="nt-reference-actions"><Button disabled={!decision} variant="primary" onClick={() => { if (decision === "Give up mine") revert(); resolve(true); close(); }}>Done</Button></div>
    </Dialog>}
  </PanelPage>;
}

function Focus() {
  const [selected, select] = useState<string | undefined>("note:0");
  const [legend, toggle] = useState(false);
  useEffect(() => reflectPanelFocus(document, { selection: selected, legend }), [selected, legend]);
  return <PanelPage title="Shared focus">
    <Scene label="Shared focus">
      <Card head={<b>Following Mina Park</b>}>
        <div style={{ display: "flex", flexWrap: "wrap", gap: "var(--mx-space-3)" }}>
          <Button onClick={() => select(selected === "note:0" ? "note:1" : "note:0")}>Next note</Button>
          <Button disabled={!selected} onClick={() => select(undefined)}>Clear selection</Button>
          <Button data-follow-legend="" aria-controls="legend" aria-expanded={legend} onClick={() => toggle(!legend)}>{legend ? "Hide legend" : "Show legend"}</Button>
        </div>
        <p id="legend">The outline shows which note Mina selected.</p>
      </Card>
      {[sample(0), sample(1)].map(note => <Card key={note.id} data-room-anchor={note.id} head={<b>{note.writer_name}</b>}>{note.body}</Card>)}
    </Scene>
  </PanelPage>;
}

function Pointers() {
  const [position, setPlace] = useState({ place: "card" });
  useEffect(() => {
    const { place } = position;
    const layer = watchGroupPointers(document, () => {});
    const point = place === "edge" ? { anchor: "panel:viewport", x: innerWidth + 120, y: innerHeight / 2 } : { anchor: "note:0", x: 0.62, y: 0.6 };
    const peer = { id: "mina", name: "Mina Park", point, seq: 1, ttl: 15000 };
    if (place !== "hidden") layer.receive([peer, { ...peer, click: true, ttl: 700 }]);
    return layer.dispose;
  }, [position]);
  return <PanelPage title="Group pointers">
    <Scene label="Group pointers">
      <Card head={<b>Review with Mina Park</b>}>
        <div style={{ display: "flex", gap: "var(--mx-space-3)", flexWrap: "wrap" }}>
          <Button onClick={() => setPlace({ place: "card" })}>On note</Button>
          <Button onClick={() => setPlace({ place: "edge" })}>Off screen</Button>
          <Button onClick={() => setPlace({ place: "hidden" })}>Hide</Button>
        </div>
      </Card>
      <Card data-room-anchor="note:0" head={<b>Handbook</b>}>{sample(0).body}</Card>
    </Scene>
  </PanelPage>;
}

// Let the real camera fit the measured cards, including after a filter or a phone resize.
function Scene({ children, anchor, label = "Handbook notes" }: {
  children: ReactNode; anchor?: string; label?: string;
}) {
  const node = useRef<HTMLDivElement>(null);
  const [bounds, setBounds] = useState({ x: 0, y: 0, width: CARD_WIDTH * 2, height: CARD_ROW + HEAD });
  useEffect(() => {
    const observer = new ResizeObserver(([{ contentRect: { width, height } }]) => setBounds({ x: 0, y: 0, width, height }));
    observer.observe(node.current!);
    return () => observer.disconnect();
  }, []);
  return <MaxitorCanvas label={label} bounds={bounds}>
    <Bring anchor={anchor ?? null} />
    <div ref={node} className="mx-catalog-scene" style={{ maxWidth: CARD_WIDTH * 2 }}>{children}</div>
  </MaxitorCanvas>;
}

function Table({ rows }: { rows: Note[] }) {
  return <table className="mx-table" style={{ tableLayout: "fixed" }}>
    <thead><tr><th style={{ width: "29%" }}>Author</th><th>Note</th></tr></thead>
    <tbody>{rows.map(row => <tr key={row.id}><td>{row.writer_name}</td><td>{row.body}</td></tr>)}</tbody>
  </table>;
}

function watchPhone(update: () => void) {
  const media = matchMedia(PHONE_MEDIA);
  media.addEventListener("change", update);
  return () => media.removeEventListener("change", update);
}

function Board({ entry: id, state }: ExampleProps) {
  const { at, against, side } = useMoment();
  const compare = against !== null;
  const query = usePanelQuery();
  const router = usePanelRouter();
  const phone = useSyncExternalStore(watchPhone, () => matchMedia(PHONE_MEDIA).matches, () => false);
  const [colours, setColours] = useState<CSSStyleDeclaration | null>(null);
  useEffect(() => {
    if (id === "panel.domain" || id === "panel.paint") setColours(getComputedStyle(document.documentElement));
  }, [id]);
  const [dialog, open] = useState(state === "dialog" || (state === "long" && id === "panel.dialog"));
  const [details, setDetails] = useState(true);
  const [drafts, setDrafts] = useState<Note[]>([]);
  const notes = useMemo(() => {
    const count = state === "empty" && ["panel.card", "panel.table", "panel.list"].includes(id) ? 0
      : !compare && ["panel.actions", "panel.dialog", "panel.page", "panel.overlays", "panel.sections", "panel.zoom", "panel.canvas"].includes(id) ? 2
      : id === "panel.status" ? 3 : id === "panel.choice-filter" ? subjects.length
      : state === "long" && ["panel.list", "panel.stepper"].includes(id) ? 48 : 4;
    const rows = [...drafts, ...Array.from({ length: count }, (_, i) => sample(i, state === "long"))];
    if (side === "a") return rows.filter(row => row.status !== "added").map(row =>
      row.id === "note:0" ? {...row, body:earlierText} : row);
    return side === "b" ? rows.filter(row => row.status !== "removed") : rows;
  }, [drafts, id, state, compare, side]);
  const filters = useMemo(() => sections(id, notes, compare, colours), [id, notes, compare, colours]);
  const base: Query = {sample:state};
  if (query.mode) { base.mode = query.mode; base.from = query.from; }
  const clear = () => router.replace({query:base});
  const initialized = useRef(false);
  useEffect(() => {
    if (initialized.current) return;
    initialized.current = true;
    if ((state === "empty" || state === "filters") && filters.length && notes.length) {
      const first = filters[0];
      const empty = state === "empty";
      const value = first.kind === "text" ? (empty ? "missing" : "handbook")
        : first.kind === "range" && first.unit === "number" ? (empty ? "100.." : "3..4")
        : first.kind === "range" ? (empty ? "..2000-01-01" : "2026-04-25..2026-04-26")
        : empty ? "" : first.rows[0].key;
      if (query[first.param] === undefined) router.replace({query: {...base, [first.param]: value}});
    }
    if (state === "filters" && matchMedia(PHONE_MEDIA).matches) document.querySelector<HTMLButtonElement>('.mx-filters-button[aria-expanded="false"]')?.click();
  }, [state, id]);

  const selected = (field: string, values: string[]) => filterOn(query[field], values);
  const authors = selected("author", notes.map(row => row.writer_id));
  const domains = selected("domain", notes.map(row => row.domain));
  const statuses = selected("change", notes.map(row => row.status));
  const visible = notes.filter(row => authors.has(row.writer_id) && domains.has(row.domain) && statuses.has(row.status)
    && row.body.toLowerCase().includes(query.text?.trim().toLowerCase() ?? "")
    && numberIn(row.minutes, query.minutes) && inRange(row.written, readRange(query.written))
    && inRange(row.updated_at, readRange(query.changed)) && (!query.layer || row.domain === query.layer));
  const steps: ChangeEntry[] = visible.flatMap(row => row.status === "unchanged" ? [] : [{
    key: row.id, title: row.writer_name, status: row.status, group: row.domain, detail: dayLabel(row.written!),
  }]);
  useCounts(compare && side !== "a" ? countsOf(steps) : null);
  const list = id === "panel.list" || query.view === "list" || (state === "long" && id === "panel.stepper");
  const [position, go] = useState<number | null>(id === "panel.diff" ? 0 : null);
  useEffect(() => go(id === "panel.diff" ? 0 : null), [id, at, against]);
  const step = position === null ? undefined : steps[position];
  const current = step && visible.find(row => row.id === step.key);
  useEffect(() => {
    // A framed page receives panel.step from its host. A direct visit has no host.
    if (window.parent !== window || !compare || !steps.length) return;
    const key = (event: KeyboardEvent) => {
      const delta = changeStepOfKey(event);
      if (delta) go(index => nextChange(index, delta, steps.length));
    };
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, [compare, steps.length]);

  const layers: Layers | undefined = ["panel.page", "panel.layers", "panel.pills"].includes(id) ? {
    default: "all", options: [
      { value: "all", label: "All", icon: "cards" },
      ...(id === "panel.page" ? ["Access"] : ["Publishing", "Access", ...(id === "panel.pills" ? ["Billing"] : [])]).map((domain, index) => ({
        value: domain, label: state === "long" && !index ? "Publishing and editorial responsibilities" : domain,
        icon: state === "long" ? undefined : index ? "action" : "note", count: notes.filter(note => note.domain === domain).length,
      })),
    ],
  } : undefined;
  const toolbar = ["panel.sections", "panel.overlays", "panel.page"].includes(id);
  const bar: BarSection[] = toolbar ? [
    { kind: "choice", param: "view", default: "cards", options: [
      { value: "cards", title: "Cards", icon: "cards" }, { value: "list", title: "List", icon: "list" },
    ] },
    { kind: "switch", title: "Note details", icon: "note", on: details, onChange: setDetails },
  ] : [];
  const cardsEnabled = toolbar || ["panel.anchored-card", "panel.card", "panel.diff", "panel.list"].includes(id);
  const readCard = (anchor: string) => {
    const note = visible.find(row => row.id === anchor);
    return note ? { title: note.writer_name, detail: note.body } : null;
  };
  const editor = useRef<HTMLElement | null>(null);
  const close = () => { open(false); editor.current?.focus(); };
  const showEditor = ["panel.page", "panel.overlays", "panel.dialog", "panel.actions"].includes(id) || !notes.length;
  const actions = state === "readonly" || !showEditor ? [] : [{ title: "New note", icon: "plus", onClick: () => { editor.current = document.activeElement as HTMLElement; open(true); } }];
  const marked = compare && query.paint !== "author";
  const cards = <div className="mx-cards" data-paint={marked ? "changes" : undefined}>
    {visible.map(note => {
      const paint = query.paint === "author" ? paletteOf(note.writer_id) : note.domain === "Publishing" ? "violet" : "teal";
      return <Card key={note.id} data-room-anchor={note.id} data-change={compare ? note.status : undefined}
        data-marked={step?.key === note.id ? "" : undefined} tabIndex={cardsEnabled ? 0 : undefined}
        style={id === "panel.paint" || query.paint === "author" ? { borderLeft: "var(--mx-ring-wide) solid var(--mx-palette-" + paint + ")" } : undefined}
        head={<>{id === "panel.person" ? <><PersonDisk name={note.writer_name} colour={colourOf(id, note.writer_id)} /><b>{note.writer_name}</b></>
          : <Writer id={note.writer_id} name={note.writer_name} time={dayLabel(note.written!)} />}{compare && <StatusIcon status={note.status} />}</>}>
        <div className={note.status === "removed" && compare ? "nt-gone" : "nt-body"}>{note.body}</div>
        {details && <div className="nt-foot" style={{ marginTop: "var(--mx-space-4)" }}>{note.domain} · {note.minutes} min{state === "readonly" ? " · Read only" : ""}</div>}
      </Card>;
    })}
  </div>;
  const empty = !notes.length ? <EmptyState title="No notes yet">Write the first note in this draft.</EmptyState>
    : <EmptyState title="Nothing to show">The filters hide every note.<p><Button onClick={clear}>Clear filters</Button></p></EmptyState>;
  const content = visible.length ? cards : empty;
  return <PanelPage title="Handbook" filters={filters} bar={bar} actions={actions} layers={layers}
    readCard={cardsEnabled ? readCard : undefined}
    stepper={compare && steps.length ? <ChangeStepper entries={steps} position={step ? position : null} onGo={go} compact={phone} /> : undefined}>
    {compare && step && current && <DiffCard beside={step.key} at={{ x: 16, y: 60 }} onClose={() => go(null)}
      target={{ title: step.title, status: step.status, note: step.status === "changed" ? undefined : current.body,
        differences: step.status === "changed" ? [{ path: ["note", "text"], change: "changed", before: "First revision", after: "Latest revision" }] : undefined,
        parts: step.status === "changed" ? [{ group: "Reviewers", status: "added", label: "Lee", differences: [] }] : undefined }} />}
    {list ? <MaxitorCanvas label="Handbook" bounds={{ x: 0, y: 0, width: LIST_WIDTH, height: listHeight(Math.min(visible.length, 16)) }}>
      <DataTable rows={visible} total={notes.length} name="Handbook" empty={notes.length ? "No rows pass the filters" : "No notes yet"} rowKey={row => row.id} anchor={row => row.id}
        change={compare ? row => row.status : undefined} columns={[
          { title: "Author", kind: "person", value: row => row.writer_name, colour: row => paletteOf(row.writer_id) },
          { title: "Note", width: details ? 2 : 4, value: row => row.body },
          { title: "Written", kind: "date", value: row => row.written },
          { title: "Minutes", kind: "number", value: row => row.minutes },
        ]} />
      {/* The table registers every anchor, including off-screen rows, before a step can bring one. */}
      <Bring anchor={step?.key ?? null} />
    </MaxitorCanvas> : <Scene anchor={step?.key}>
      {id === "panel.table" && visible.length ? <Table rows={visible} /> : content}
    </Scene>}
    {dialog && <Editor onClose={close} long={state === "long"} onSave={body => {
      setDrafts(rows => [{ ...sample(0), id: "draft:" + rows.length, body, status: "added" }, ...rows]);
      clear();
      close();
    }} />}
  </PanelPage>;
}

export function PageExamples(props: ExampleProps) {
  switch (props.entry) {
    case "panel.empty": return <Result state={props.state} />;
    case "panel.date": case "panel.date-range": case "panel.calendar": return <Calendar {...props} />;
    case "panel.button": case "panel.icon": return <Actions {...props} />;
    case "panel.versions": return <Versions state={props.state} />;
    case "panel.note-heading": case "panel.note-tools": case "panel.note-marking": case "panel.note-warning": return <Notes {...props} />;
    case "panel.focus-preview": return <Focus />;
    case "panel.pointers": return <Pointers />;
    case "panel.form-preview": return <Form state={props.state} />;
    default: return <Board {...props} />;
  }
}
