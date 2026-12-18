import { expect, it } from "vitest";
import { EventsGraph, ROOT_KIND, explore, explorerCounts, links, portKey, roots } from "../src/lib/eventsExplorer";
import type { EventsExplorerPayload } from "../src/model/eventsExplorer";

const domain = "OrganizationDomain";
const action = "AcceptInvitationAction";
const event = "InvitationAcceptedEvent";
const fields = ["account_id", "invitation_id", "is_admin", "organization_id", "user_id"];
const payload: EventsExplorerPayload = {
  domains: [{ id: domain, label: domain, short_label: domain, accent_color: "#119977", vocabulary: true }],
  actions: [{ id: action, domain_id: domain, label: action, short_label: action }],
  events: [{ id: event, label: event, fields: fields.map(name => ({ name, type: "str", description: "" })), diff: "changed" }],
  holds: [{ domain_id: domain, event_id: event }],
  emits: [{ action_id: action, method_id: action + ":accept", method: "accept", kind: "SummaryAspect", event_id: event }],
};
const graph = new EventsGraph(payload);
const filters = { domains: new Set([domain]), off: new Set<string>() };
it.each(["domains", "events", "actions"] as const)("starts with %s and expands the requested ports", mode => {
  const initial = roots(mode, filters, graph);
  const shown = (opened: Set<string>) => explore(initial, opened, filters, ROOT_KIND[mode], graph);
  expect(shown(new Set()).depth.size).toBe(1);
  const ports = new Set([portKey("domain:" + domain, "events"), portKey("event:" + event, "actions"),
    portKey("event:" + event, "domains"), portKey("action:" + action, "events")]);
  const expanded = links(shown(ports), ports, graph);
  expect(expanded.find(link => link.kind === "holds")?.id).toBe("h|" + domain + "|" + event);
  expect(expanded.find(link => link.kind === "emits")?.methods).toEqual([{ method: "accept", kind: "SummaryAspect" }]);
  expect(graph.events.get(event)?.fields.map(field => field.name)).toEqual(fields);
  expect(explorerCounts(payload)).toEqual({ added: 0, removed: 0, changed: 1 });
});
