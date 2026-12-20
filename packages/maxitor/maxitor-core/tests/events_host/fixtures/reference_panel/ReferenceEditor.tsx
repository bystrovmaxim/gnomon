"use client";

import { Button, Icon, PanelPage, PersonDisk, useOpenPanel, usePanelQuery, useTabReadOnly } from "@maxitor/panel";
import { tabContext, useFollowEditor, usePrivateDraft, watchTab } from "@maxitor/panel/collaboration";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useRef, useState, useSyncExternalStore } from "react";

import { Icon as Mark } from "./marks";
import { ReferencePicker } from "./ReferencePicker";
import { kindOf, Refused, request, same, type Card, type Change, type Choice, type Destination, type Link } from "./referenceClient";
import "./references.css";

type Props = { plugin: string; title: string; label: string; initial: { key: string; title: string; text: string } };
type Notice = { tone: "info" | "ok" | "warn"; title: string; message?: string; retry?: string };
type Intent = { url: string; body: { operation_id: string }; entry: Link };

export function ReferenceEditor(props: Props) {
  const { org } = useParams<{ org: string }>();
  const query = usePanelQuery();
  const requested = props.label === "Task" ? query.task : undefined;
  const key = requested ?? props.initial.key;
  return <PanelPage title={props.title}>
    <Editor {...props} key={JSON.stringify([org, key])} objectKey={key} direct={!!requested}
      api={`/p/${props.plugin}/api/${encodeURIComponent(org)}`} historical={!!(query.at || query._against)} />
  </PanelPage>;
}

function Editor({ api, label, objectKey, initial, direct, historical }: Props & {
  api: string; objectKey: string; direct: boolean; historical: boolean;
}) {
  const tab = useSyncExternalStore(watchTab, tabContext, tabContext);
  const following = useTabReadOnly();
  const locked = following || historical || !tab.binding;
  const open = useOpenPanel();
  const [card, show] = useState<Card>();
  const [draft, edit] = useState<string | null>(null);
  const [notice, inform] = useState<Notice>();
  const [dialog, select] = useState<{ entry: Link; removing: boolean }>();
  const [waiting, wait] = useState<Intent>();
  const [busy, setBusy] = useState(false);
  const opener = useRef<HTMLButtonElement | null>(null);
  const heading = useRef<HTMLHeadingElement>(null);
  const sequence = useRef(0);
  const caption = label + " " + objectKey;
  const dirty = draft !== null && draft !== card?.text;
  const read = useCallback(async (create = false) => {
    const revision = ++sequence.current;
    const current = async () => (await request<{ items: Card[] }>(api + "/items")).items.find(item => item.source.key === objectKey);
    try {
      let item = await current();
      if (!item && revision === sequence.current && create && !direct && !tabContext().readOnly) {
        try {
          item = await request<Card>(api + "/items", "POST", initial);
        } catch (error) {
          if (!(error instanceof Refused && error.status === 409)) throw error;
          item = await current();
        }
      }
      if (!item) throw new Refused(404, "not_found");
      // A slot holds only an identity. Show a title exclusively from the reader's matching live selection.
      const links = item.slots;
      const active = new Set(links.filter(slot => slot.target).map(slot => slot.relation));
      const options = new Map<string, Choice[]>();
      await Promise.all([...active].map(async relation => {
        const url = api + "/selection?relation=" + encodeURIComponent(relation);
        const choices = await request<{ items: Choice[] }>(url).catch(() => ({ items: [] }));
        options.set(relation, choices.items);
      }));
      if (revision !== sequence.current) return false;
      show({ ...item, slots: links.map(link => ({
        ...link, title: options.get(link.relation)?.find(option => same(link.target, option.target))?.title,
      })) });
      if (direct) requestAnimationFrame(() => heading.current?.focus());
      return true;
    } catch {
      if (revision === sequence.current) {
        show(undefined);
        select(undefined);
        inform({ tone: "warn", title: `This ${label.toLowerCase()} is unavailable`, retry: "Check again" });
      }
      return false;
    }
  }, [api, direct, initial, label, objectKey]);

  useEffect(() => {
    if (locked) select(undefined);
  }, [locked]);

  useEffect(() => {
    if (!tab.binding) return;
    // Follow locks the editor immediately. Reload only when the host confirms the new tab revision.
    select(undefined);
    inform(undefined);
    void read(!historical && !tabContext().readOnly);
    return () => { sequence.current++; };
  }, [read, historical, tab.binding, tab.revision]);

  useEffect(() => {
    if (!card?.slots.some(link => link.pending) || busy) return;
    const timer = setTimeout(() => void read(), 1500);
    return () => clearTimeout(timer);
  }, [card, busy, read]);

  const save = async () => {
    if (!card || locked || busy) return false;
    if (!dirty) return true;
    setBusy(true);
    try {
      await request<Card>(api + "/items", "PATCH", { source: card.source, title: card.title, text: draft });
      edit(null);
      if (await read()) inform({ tone: "ok", title: "Description saved" });
      return true;
    } catch {
      inform({ tone: "warn", title: "Couldn’t save the description", message: "Your edits are still here." });
      return false;
    } finally {
      setBusy(false);
    }
  };
  useFollowEditor(dirty, save, () => edit(null));
  usePrivateDraft("description", dirty, draft, edit);

  function close() {
    select(undefined);
    requestAnimationFrame(() => opener.current?.focus());
  }

  async function follow(entry: Link) {
    if (locked || !card || !entry.target) return;
    const { relation, slot } = entry;
    try {
      const { owner, panel } = await request<Destination>(api + "/references/open", "POST", { source: card.source, relation, slot });
      if (panel.query[kindOf(entry)] !== entry.target.key || tabContext().readOnly) throw new Refused(404, "not_found");
      open(owner, panel.path, panel.query);
    } catch {
      show({ ...card, slots: card.slots.map(s => s.slot.id === slot.id ? { ...s, title: null } : s) });
      inform({ tone: "warn", title: "This " + kindOf(entry) + " is unavailable",
        message: "You can still remove the link from the " + label.toLowerCase() + ".", retry: "Check again" });
    }
  }

  async function commit(intent: Intent) {
    if (!card || locked || busy) return;
    setBusy(true);
    select(undefined);
    const { entry } = intent;
    const kind = kindOf(entry);
    const pending: Notice = { tone: "info", title: "Checking whether your link was saved",
      message: "Keep working on the " + label.toLowerCase() + ". We’ll check this change before you can edit the link again.", retry: "Check status" };
    try {
      const result = await request<Change>(intent.url, "POST", intent.body);
      if (result.operation_id !== intent.body.operation_id || result.outcome === "pending") {
        wait(intent);
        inform(pending);
        return;
      }
      wait(undefined);
      if (await read()) {
        inform(result.outcome === "saved" ? {
          tone: "ok", title: intent.url.endsWith("/detach") ? "Link removed from this " + label.toLowerCase() : "Link confirmed",
        } : { tone: "warn", title: "Couldn’t save this link", message: "Your edits and original link are intact.", retry: "Check again" });
      }
    } catch (error) {
      if (!(error instanceof Refused) || error.status >= 500) {
        wait(intent);
        inform(pending);
      } else {
        wait(undefined);
        if (await read()) inform(error.status === 409 ? {
          tone: "warn", title: "The " + entry.label.toLowerCase() + " changed",
          message: "Your edits are still here. Review the current link before replacing it.", retry: "Review current link",
        } : { tone: "warn", title: "This " + kind + " is unavailable", message: "Your edits and original link are intact.", retry: "Check again" });
      }
    } finally {
      setBusy(false);
      requestAnimationFrame(() => {
        const row = document.getElementById("slot-" + entry.slot.id);
        const target = row?.querySelector<HTMLButtonElement>(".ref-buttons button:enabled") ?? heading.current;
        target?.focus();
      });
    }
  }

  function change(entry: Link, choice: Choice | null) {
    if (!card || locked) return;
    const action = !choice ? "detach" : entry.target ? "replace" : "attach";
    const body = {
      operation_id: crypto.randomUUID(), source: card.source, slot: entry.slot, relation: entry.relation,
      ...(choice ? { owner: entry.owner, target: choice.target } : {}),
    };
    void commit({ entry, body, url: api + "/references/" + action });
  }

  function retry() {
    if (waiting) void commit(waiting);
    else {
      inform(undefined);
      void read(!card && !locked);
    }
  }

  const feedback = notice && <div className={"ref-alert " + notice.tone} role="status">
    {notice.tone === "ok" ? <Mark.check /> : notice.tone === "warn" ? <Mark.alert /> : <Mark.info />}
    <div><strong>{notice.title}</strong>{notice.message && <p>{notice.message}</p>}
      {notice.retry && !locked && <Button variant="link" disabled={busy} onClick={retry}>{notice.retry}</Button>}</div>
  </div>;
  if (!card) return feedback ?? <div className="ref-empty" role="status">Loading…</div>;
  return <article className="mx-card ref-editor">
    <header className="ref-head"><span>{caption}</span><span>{card.caption}</span></header>
    <h1 tabIndex={-1} ref={heading}>{card.title}</h1>
    <div className="ref-author"><PersonDisk name={card.author} colour="teal" /> {card.author}</div>
    <label className="ref-field">Description
      <textarea rows={3} readOnly={locked || busy} value={draft ?? card.text} onChange={e => edit(e.currentTarget.value)} data-follow-private="" />
    </label>
    <div className="ref-heading"><h2>{label === "Task" ? "Attachments" : "Links"}</h2></div>
    {following ? <div role="status" className="ref-alert info"><Mark.info />You can view this {label.toLowerCase()}. Stop following to make changes.</div> : feedback}
    {card.slots.map(entry => {
      const kind = kindOf(entry);
      const pending = waiting?.entry.slot.id === entry.slot.id || entry.pending;
      const disabled = locked || busy || !!waiting || pending;
      const target = entry.target && entry.title;
      const changeLink = (text: string, removing = false) =>
        <Button aria-label={text + " · " + entry.label} disabled={disabled || (!removing && !!entry.target && !target)}
          onClick={e => { opener.current = e.currentTarget; select({ entry, removing }); }}>
          {!entry.target && <Mark.plus />}{text}
        </Button>;
      return <div className="ref-slot" id={"slot-" + entry.slot.id} key={entry.slot.id}>
        <span className="ref-symbol"><Icon name="note" /></span>
        <div className="ref-value" data-follow-private="">
          <span className="ref-label">{entry.label}{target && entry.target?.type === "task" && " · Task " + entry.target.key}</span>
          {pending ? <span className="ref-muted">Checking the saved link…</span> : target && !locked
            ? <Button variant="link" onClick={() => follow(entry)} disabled={busy}>{target}</Button>
            : <span className="ref-muted">{target || (entry.target ? "Linked " + kind : "No " + kind + " linked")}</span>}
        </div>
        <div className="ref-buttons">
          {entry.target ? <>{changeLink("Replace")}{changeLink("Remove", true)}</> : changeLink("Link " + kind)}
        </div>
      </div>;
    })}
    <footer className="ref-footer"><span>{locked ? "Read only" : "Link changes save separately."}</span>
      <Button variant="primary" disabled={locked || busy} onClick={save}>Save description</Button>
    </footer>
    {dialog && !locked && <ReferencePicker api={api} caption={caption} entry={dialog.entry}
      removing={dialog.removing} close={close} apply={choice => change(dialog.entry, choice)} />}
  </article>;
}
