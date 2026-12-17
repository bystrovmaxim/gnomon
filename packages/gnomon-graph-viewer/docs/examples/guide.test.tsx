import { readFileSync } from "node:fs";
import { gunzipSync } from "node:zlib";
import { renderToStaticMarkup } from "react-dom/server";
import { expect, it, vi } from "vitest";
import {
  createRegion, type Command, type DiagramReader, type Notice, type Operation, type RequestFor,
  type ResultFor, type Target,
} from "gnomon-graph-viewer";
import { revisionsFor } from "gnomon-graph-viewer/panel";
import { Family, inputFor, scopes } from "./families";
import { selectionAfter } from "./interactions";

// No Maxitor shell in jsdom. The installed A and B browser checks exercise its hooks and canvas.
vi.mock("@maxitor/panel", () => ({}));

// The demonstration plugins ship the same two captured graphs. Only expose the five reads used here.
const fixture = process.env.DIAGRAM_FIXTURE ?? "../../tests/shared_diagrams/resources/diagrams.json.gz";
const { reads: { B } } = JSON.parse(gunzipSync(readFileSync(fixture)).toString());
const invitationId = scopes.invitation.lifecycle_graph_node_id;
const permitted = {
  overview: B.overview[""],
  entities: B.entities["0:"],
  useCases: B.useCases[""],
  events: B.events[""].events_explorer,
  lifecycle: B.lifecycle[invitationId],
};
const now = revisionsFor({ at: null, against: null, side: null, milestone: null });

async function read<K extends Operation>({ input, kind, query }: RequestFor<K>, signal: AbortSignal): Promise<ResultFor<K>> {
  signal.throwIfAborted();
  if (input.source !== "demo" || input.revisions.mode !== "one" || input.revisions.revision !== "now" ||
      !Object.hasOwn(permitted, kind) || !("side" in query) || query.side !== "b" ||
      (kind === "lifecycle" && (!("id" in query) || query.id !== invitationId))) {
    throw Object.assign(new Error("Unavailable"), { status: 403 });
  }
  return permitted[kind as keyof typeof permitted];
}

it("reads the five families at Now", async () => {
  const open = (family: keyof typeof scopes) => createRegion(inputFor(family, "demo", now), read);
  const regions = [open("map"), open("erd"), open("actions"), open("events"), open("invitation")];
  const [map, erd, actions, events, invitation] = regions;
  try {
    const b = { side: "b" } as const;
    expect(now).toEqual({ mode: "one", revision: "now" });
    expect((await map.read("overview", b)).areas).toHaveLength(8);
    expect((await erd.read("entities", { ...b, domains: [], oneHop: false })).domain_slices).toHaveLength(7);
    expect((await actions.read("useCases", { ...b, domain: null })).actions).toHaveLength(119);
    expect((await events.read("events", b)).events).toHaveLength(97);
    const result = await invitation.read("lifecycle", { ...b, id: invitationId });
    expect(result.states.map(state => state.key)).toEqual(["sent", "accepted", "declined", "withdrawn", "expired"]);
  } finally {
    regions.forEach(region => region.release());
  }
});

it("keeps the same ordered pair in both panes", () => {
  const a = { at: "B", against: "A", side: "a", milestone: null } as const;
  expect(revisionsFor(a)).toEqual({ mode: "split", before: "B", after: "A", side: "a" });
  expect(revisionsFor({ ...a, at: "A", against: "B", side: "b" }))
    .toEqual({ mode: "split", before: "B", after: "A", side: "b" });
});

it("rejects invalid input before reading", () => {
  const input = { ...inputFor("invitation", "demo", now), generation: -1 };
  const unused = vi.fn(read);
  expect(renderToStaticMarkup(<Family input={input} read={unused} />)).toContain("Invalid diagram input");
  expect(unused).not.toHaveBeenCalled();
});

it("stops the denied region and keeps its neighbour usable", async () => {
  const notices: Notice[] = [];
  const left = createRegion(inputFor("events", "private", now, "left"), read, n => notices.push(n));
  const right = createRegion(inputFor("events", "demo", now, "right"), read);
  try {
    await expect(left.read("events", { side: "b" })).rejects.toThrow("denied");
    expect(notices).toMatchObject([{ category: "denied", retry: false }]);
    expect(left.signal.aborted).toBe(true);
    expect((await right.read("events", { side: "b" })).events).toHaveLength(97);
  } finally {
    left.release();
    right.release();
  }
});

it("retries a resource failure in place", async () => {
  const notices: Notice[] = [];
  let offline = true;
  const loader: DiagramReader = (request, signal) => {
    if (offline) return Promise.reject({ category: "resource" });
    return read(request, signal);
  };
  const region = createRegion(inputFor("map", "demo", now), loader, n => notices.push(n));
  try {
    await expect(region.read("overview", { side: "b" })).rejects.toThrow("resource");
    expect(notices).toMatchObject([{ category: "resource", retry: true }]);
    offline = false;
    expect((await region.read("overview", { side: "b" })).state).toBe("ready");
  } finally {
    region.release();
  }
});

it("applies Follow without echo and ignores input after release", () => {
  const commands: Command[] = [];
  const notices: Notice[] = [];
  let selected: Target | null = null;
  const region = createRegion(inputFor("invitation", "demo", now), read, notice => {
    selected = selectionAfter(selected, notice);
    notices.push(notice);
  }, command => commands.push(command));
  const target = { kind: "node", id: invitationId + ":sent" } as const;
  region.notify({ kind: "selected", target });
  expect(selected).toEqual(target);
  region.notify({ kind: "bounds", width: 720, height: 480 });
  const frame = { kind: "frame", view: { x: 18, y: 22, zoom: 1.5 } } as const;
  region.apply(frame);
  region.notify({ kind: "cleared" });
  expect(selected).toBeNull();
  region.release();
  region.notify({ kind: "selected", target });
  region.apply(frame);
  expect(notices.map(n => n.kind)).toEqual(["selected", "bounds", "cleared"]);
  expect(commands).toEqual([frame]);
  expect(region.signal.aborted).toBe(true);
});
