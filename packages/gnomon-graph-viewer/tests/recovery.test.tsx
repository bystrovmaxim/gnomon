import { expect, it, vi } from "vitest";
import { createRegion, validate, type DiagramInput, type DiagramReader } from "../src/contract";
import { buildLifecycleFsmDotSource } from "../src/lib/buildLifecycleFsmDotSource";
import { checkEndpoints } from "../src/shared/lifetime";
import type { LifecycleFiniteAutomatonPayload } from "../src/model/lifecycleFiniteAutomaton";

const input: DiagramInput = {
  version:1, instance:"frame", source:"org", generation:1, region:"main", revisions:{mode:"one",revision:"now"},
  scope:{kind:"lifecycle_fsm", lifecycle_graph_node_id:"inv",host_entity_interchange_id:"invitation"},
};
const data: LifecycleFiniteAutomatonPayload = {
  lifecycle_graph_node_id:"inv", host_entity_type_qualname:"invitation", field_name:"status",
  lifecycle_class_qualname:"State", initial_state_keys:[], states:[], transitions:[],
};

it("allows an empty filtered scene but rejects unknown inputs and missing endpoints before layout", () => {
  expect(() => checkEndpoints("lifecycle", data)).not.toThrow();
  expect(() => validate({...input, scope:{kind:"external"} as never})).toThrow();
  expect(() => checkEndpoints("lifecycle",{...data,transitions:[{id:"x",source:"gone",target:"missing"}]})).toThrow();
});

it("treats hostile labels as data, never a second DOT command", () => {
  const label = 'a"]; evil [label="bad';
  const dot = buildLifecycleFsmDotSource({...data,states:[{id:"s",key:"s",display_name:label,
    transitions:[],state_type:"initial"}]});
  expect(dot).not.toContain(label);
});

it("reports a missing asset locally and permits a corrected retry", async () => {
  const notices = vi.fn();
  const read = vi.fn().mockRejectedValueOnce({category:"resource"}).mockResolvedValueOnce(data) as DiagramReader;
  const region = createRegion(input, read, notices);
  const request = {id:"inv",side:"b"} as const;
  await expect(region.read("lifecycle", request)).rejects.toThrow("resource");
  expect(notices).toHaveBeenCalledWith(expect.objectContaining({ category:"resource",retry:true }));
  await expect(region.read("lifecycle", request)).resolves.toEqual(data);
});
