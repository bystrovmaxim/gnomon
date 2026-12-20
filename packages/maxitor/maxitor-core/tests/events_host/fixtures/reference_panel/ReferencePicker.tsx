"use client";

import { Button, Dialog, Icon } from "@maxitor/panel";
import { useEffect, useRef, useState, type KeyboardEvent } from "react";

import { Icon as Mark } from "./marks";
import { kindOf, request, same, type Choice, type Link } from "./referenceClient";

export function ReferencePicker({ api, caption, entry, removing, close, apply }: {
  api: string;
  caption: string;
  entry: Link;
  removing: boolean;
  close: () => void;
  apply: (choice: Choice | null) => void;
}) {
  const [selected, choose] = useState<Choice | null>(null);
  const [search, filter] = useState("");
  const [choices, setChoices] = useState<Choice[] | "loading" | "error">("loading");
  const [attempt, reload] = useState(0);
  const field = useRef<HTMLInputElement>(null);
  const heading = useRef<HTMLHeadingElement>(null);
  const kind = kindOf(entry);
  const confirm = removing || selected !== null;
  const title = confirm ? removing ? "Remove link?" : "Replace link?" : (entry.target ? "Replace " : "Link ") + kind;
  const loading = choices === "loading";
  const retry = () => {
    setChoices("loading");
    reload(n => n + 1);
  };

  useEffect(() => {
    if (confirm) return;
    const controller = new AbortController();
    const url = api + "/selection?relation=" + encodeURIComponent(entry.relation);
    request<{ items: Choice[] }>(url, "GET", undefined, controller.signal)
      .then(data => { if (!controller.signal.aborted) setChoices(data.items); })
      .catch(() => { if (!controller.signal.aborted) setChoices("error"); });
    return () => controller.abort();
  }, [api, entry.relation, attempt, confirm]);

  useEffect(() => {
    const frame = requestAnimationFrame(() => (confirm || !Array.isArray(choices) ? heading : field).current?.focus());
    return () => cancelAnimationFrame(frame);
  }, [confirm, choices]);

  function trap(event: KeyboardEvent) {
    if (event.key !== "Tab") return;
    const controls = event.currentTarget.querySelectorAll<HTMLElement>("button:not(:disabled),input:not(:disabled)");
    const first = controls[0], last = controls[controls.length - 1];
    if (event.shiftKey && (event.target === first || event.target === heading.current)) {
      event.preventDefault();
      last?.focus();
    } else if (!event.shiftKey && event.target === last) {
      event.preventDefault();
      first?.focus();
    }
  }

  const matching = Array.isArray(choices) ? choices.filter(option =>
    option.title.toLocaleLowerCase().includes(search.trim().toLocaleLowerCase()),
  ) : [];
  return <Dialog title={title} heading={false} onClose={close}>
    <div className="ref-picker" onKeyDown={trap} data-follow-private="">
      <div className="ref-heading">
        <h2 tabIndex={-1} ref={heading}>{title}</h2>
        <Button variant="icon" aria-label="Close" onClick={close}><Mark.x /></Button>
      </div>
      <p className="ref-muted">{caption} · {entry.label}</p>
      {confirm ? <>
        <div className="ref-box">
          <div className="ref-change"><span className="ref-label">{removing ? "Remove" : "Current"}</span>
            <strong>{entry.title || "Linked " + kind}</strong></div>
          {selected && <div className="ref-change"><span className="ref-label">New</span><strong>{selected.title}</strong></div>}
        </div>
        <p>{removing ? `Only this link will be removed. The ${kind} stays in ${kind === "task" ? "Tasks" : "Notes"}.` :
          "The current link stays in place until the new one is saved."}</p>
        <div className="ref-buttons">
          <Button onClick={close}>Cancel</Button>
          <Button variant={removing ? "danger" : "primary"} onClick={() => apply(selected)}>
            {removing ? "Remove link" : "Replace link"}
          </Button>
        </div>
      </> : <>
        <label className="ref-find">
          <Mark.search />
          <input ref={field} aria-label={`Search available ${kind}s`} value={search}
            placeholder={kind === "task" ? "Search tasks" : "Search published notes"}
            onChange={event => filter(event.target.value)} disabled={!Array.isArray(choices)} />
        </label>
        {!Array.isArray(choices) ? <div className={"ref-alert " + (loading ? "info" : "warn")} role="status">
          {loading ? <Mark.info /> : <Mark.alert />}
          <div><strong>{loading ? `Loading ${kind === "task" ? "tasks" : "published notes"}…` : `Couldn’t load ${kind}s`}</strong>
            {!loading && <p>Your current link is unchanged.</p>}
            <Button variant="link" onClick={retry}>{loading ? "Refresh" : "Try again"}</Button>
          </div>
        </div> : <div>
          {matching.map(option => {
            const current = same(entry.target, option.target);
            return <button type="button" className="ref-option" key={option.target.lifetime} disabled={current}
              onClick={() => entry.target ? choose(option) : apply(option)}>
              <Icon name="note" />
              <span className="ref-value">
                <strong>{option.title}</strong>
                <span className="ref-muted">{kind === "task" ? "Task " + option.target.key : "Published note"} · {option.author}</span>
              </span>
              {current ? "Current" : <Mark.left />}
            </button>;
          })}
          {!matching.length && <div className="ref-empty" role="status">No matching {kind}s.</div>}
        </div>}
        <div className="ref-buttons"><Button onClick={close}>Cancel</Button></div>
      </>}
    </div>
  </Dialog>;
}
