import { expect, it } from "vitest";
import { buildLifecycleFsmDotSource } from "../src/lib/buildLifecycleFsmDotSource";
import { lifecycleCounts, markLifecycle, mergeLifecycles } from "../src/lib/lifecycleDiff";
import type { LifecycleFiniteAutomatonPayload } from "../src/model/lifecycleFiniteAutomaton";

const host = "maxitor.core.entities.InvitationCoreEntity";
const id = host + ":lifecycle:status";
const outcomes = ["accepted", "declined", "withdrawn", "expired"];
const invitation: LifecycleFiniteAutomatonPayload = {
  lifecycle_graph_node_id: id, host_entity_type_qualname: host, field_name: "status",
  lifecycle_class_qualname: "maxitor.core.entities.InvitationLifecycle", initial_state_keys: ["sent"],
  states: ["sent", ...outcomes].map(key => ({
    id: id + ":" + key, key, display_name: key[0].toUpperCase() + key.slice(1),
    state_type: key === "sent" ? "initial" : "final", transitions: key === "sent" ? outcomes : [],
  })),
  transitions: outcomes.map(target => ({
    id: id + ":sent|lifecycle_transition|" + id + ":" + target + "|sent", source: "sent", target,
  })),
};

it.each(["LR", "TB"] as const)("keeps the invitation outcomes and directions in Dot %s", direction => {
  const dot = buildLifecycleFsmDotSource(invitation, direction);
  expect(dot).toContain("rankdir=" + direction);
  expect(dot).toContain('__gv_lifecycle_entry -> "sent"');
  for (const state of outcomes) {
    expect(dot).toContain('"sent" -> "' + state + '"');
    expect(dot).toContain('"' + state + '" -> __gv_lifecycle_exit');
  }
});

it("marks states and transitions without counting entry or exit arrows", () => {
  const counts = { added: 0, removed: 0, changed: 0 };
  const merged = mergeLifecycles(null, invitation);
  const marked = markLifecycle(merged, {
    nodes: { [id + ":sent"]: "changed" }, edges: { [invitation.transitions[0].id]: "added" },
    counts: { nodes: counts, edges: counts },
  });
  expect(marked.exits).toHaveLength(4);
  expect(lifecycleCounts(marked)).toEqual({ ...counts, added: 1, changed: 1 });
});
