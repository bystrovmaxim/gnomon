"use client";

import { useEffect, useMemo, useState } from "react";
import { Button, Dialog, Icon, MaxitorCanvas, useCanvas, useSharedDialog } from "@maxitor/panel";

import { countLabel, describe, eventLabel, feedLayout, fieldRows, HEADER, ROW, sourceLabel, visibleRows, type Entry } from "./journal";
import styles from "./feed.module.css";

const day = new Intl.DateTimeFormat("en-GB", { year: "numeric", month: "short", day: "numeric" });
const clock = new Intl.DateTimeFormat("en-GB", { hour: "2-digit", minute: "2-digit", second: "2-digit", hourCycle: "h23" });

function EventDetails({ entry, close }: { entry: Entry; close: () => void }) {
  useEffect(() => {
    const opener = document.activeElement;
    return () => {
      if (opener instanceof HTMLElement && opener.isConnected) opener.focus({ preventScroll: true });
    };
  }, []);
  const fields = fieldRows(entry.fields);
  const summary = describe(entry);
  return <Dialog title={eventLabel(entry.event)} onClose={close}>
    {summary && <p className={styles.detail}>{summary}</p>}
    {fields.length > 0 && <section className={styles.payload} aria-label="Event fields">
      <dl className={styles.fields}>
        {fields.map(({ name, value }) => <div key={name}>
          <dt><code>{name}</code></dt>
          <dd>{value}</dd>
        </div>)}
      </dl>
    </section>}
    <dl className={styles.fields}>
      <dt>Source</dt><dd>{sourceLabel(entry.writer)}</dd>
      <dt>Written</dt><dd>{entry.written_at}</dd>
      <dt>Saved</dt><dd>{entry.saved_at}</dd>
      <dt>Channel</dt><dd>{entry.channel}</dd>
      <dt>Level</dt><dd>{entry.level}</dd>
      <dt>Event</dt><dd><code>{entry.event}</code></dd>
      <dt>Writer</dt><dd><code>{entry.writer}</code></dd>
      <dt>Event ID</dt><dd><code>{entry.id}</code></dd>
    </dl>
    <div className={styles.actions}><Button autoFocus onClick={close}>Close</Button></div>
  </Dialog>;
}

type Props = { entries: Entry[]; more: boolean };

function Rows({ entries, more, layout }: Props & { layout: ReturnType<typeof feedLayout> }) {
  const { camera, viewport, register } = useCanvas();
  const top = -camera.y / camera.zoom;
  const { start, end } = visibleRows(entries.length, top, viewport.height / camera.zoom);
  const indexes = useMemo(() => new Map(entries.map((entry, i) => [entry.id, i])), [entries]);
  useEffect(() => register(anchor => {
    const index = indexes.get(anchor);
    return index === undefined ? null : layout.row(index);
  }), [indexes, layout, register]);

  const [opened, setOpened] = useState<string | null>(null);
  const shared = useSharedDialog(opened ? "event:" + opened : null);
  const active = shared?.startsWith("event:") ? shared.slice(6) : opened;
  const index = active ? indexes.get(active) : undefined;
  const height = HEADER + entries.length * ROW;
  return <section aria-label="Organization events" className={styles.feed}
    style={{ left: layout.x, width: layout.width, height }}>
    <header className={styles.header} style={{ top: Math.min(Math.max(top, 0), height - HEADER), height: HEADER }}>
      <h2>Organization events</h2>
      <span>{countLabel(entries.length, more)}</span>
    </header>
    {entries.slice(start, end).map((entry, offset) => {
      const source = sourceLabel(entry.writer);
      const title = eventLabel(entry.event);
      const detail = describe(entry);
      const date = new Date(entry.written_at);
      const icon = entry.writer === "core" ? "event" : entry.writer === "io.github.bystrovmaxim.notes" ? "note" : "cards";
      return <article key={entry.id} className={styles.row}
        style={{ top: layout.row(start + offset).y, height: ROW }} data-room-anchor={entry.id}>
        <span className={styles.icon} data-icon={icon}><Icon name={icon} /></span>
        <div className={styles.content}>
          <strong title={entry.event}>{title}</strong>
          <div className={styles.context}>
            <span title={entry.writer}>{source}</span>
            {detail && <span className={styles.summary} title={detail}>{detail}</span>}
          </div>
        </div>
        <time dateTime={entry.written_at} title={entry.written_at}>
          {clock.format(date)}<span>{day.format(date)}</span>
        </time>
        <Button variant="icon" aria-label={"Details for " + title + " from " + source}
          aria-haspopup="dialog" onClick={() => setOpened(entry.id)}><Icon name="chevron" /></Button>
      </article>;
    })}
    {index !== undefined && <EventDetails entry={entries[index]} close={() => setOpened(null)} />}
  </section>;
}

export function EventFeed(props: Props) {
  const [width, setWidth] = useState(() => typeof window === "undefined" ? 844 : window.innerWidth);
  useEffect(() => {
    const resize = () => setWidth(window.innerWidth);
    window.addEventListener("resize", resize);
    return () => window.removeEventListener("resize", resize);
  }, []);
  const layout = useMemo(() => feedLayout(width), [width]);
  return <MaxitorCanvas label="Organization events" bounds={layout.bounds}>
    <Rows {...props} layout={layout} />
  </MaxitorCanvas>;
}
