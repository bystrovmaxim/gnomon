import { expect, it } from "vitest";
import { buildDomainUseCaseDotBundle } from "../src/lib/buildDomainUseCaseDotSource";
import { filterUseCaseDiagramByDomains } from "../src/lib/filterUseCaseDiagramByDomains";
import { useCaseBase } from "../src/lib/useCaseDiff";
import type { DomainUseCaseDiagramPayload } from "../src/model/domainUseCaseDiagram";

const actor = new URL("../src/assets/useCaseRoleActor.svg", import.meta.url).href;

const domain = { id: "OrganizationDomain", label: "Organization", short_label: "Org", accent_color: "#119977" };
const action = (id: string, domain_id: string) => ({
  id, label: id, short_label: id, domain_id, domain_short_label: domain_id, accent_color: domain.accent_color, role_ids: [],
});
const system: DomainUseCaseDiagramPayload = {
  domain, actions: [action("AcceptInvitationAction", domain.id), action("Notify", "messages"), action("Store", "audit")],
  roles: [{ id: "AccountRole", label: "AccountRole", short_label: "AccountRole" }],
  edges: [
    { id: "actor", edge_kind: "association", source_id: "AcceptInvitationAction", target_id: "AccountRole" },
    { id: "next", edge_kind: "include", source_id: "AcceptInvitationAction", target_id: "Notify" },
    { id: "far", edge_kind: "depends", source_id: "Notify", target_id: "Store" },
  ],
};
const scope = filterUseCaseDiagramByDomains(system, new Set([domain.id]));
it("keeps the actor and only the immediate neighbor when a domain expands", () => {
  expect(scope.roles).toEqual(system.roles);
  expect(scope.actions).toHaveLength(1);
  expect(useCaseBase(system, scope).actions.map(a => a.id)).toEqual(["AcceptInvitationAction", "Notify"]);
});
it.each([["dot", "LR"], ["dot", "TB"], ["neato", "LR"], ["fdp", "LR"]] as const)(
  "draws actor → action through the production asset in %s %s", (layoutEngine, direction) => {
    for (const data of [system, scope]) {
      const { dot } = buildDomainUseCaseDotBundle(data, direction, { roleActorImageUrl: actor }, { layoutEngine, boundary: false });
      expect(dot).toContain("r_AccountRole -> a_AcceptInvitationAction");
      expect(dot).toContain(actor);
      if (layoutEngine === "dot") expect(dot).toContain("rankdir=" + direction);
    }
  },
);
