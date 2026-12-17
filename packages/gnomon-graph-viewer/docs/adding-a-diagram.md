# How to add a diagram family

[Package overview](../README.md) · [Drawing API](api.md) · [Run the examples](setup.md)

Use this guide when changing the library itself. A plugin selects a supported drawing and supplies data through its own authorized reader. The supported families are compiled into a package release. Installing a plugin does not register a new renderer in other applications.

## Decide whether you need a family

If only the starting point changes, reuse the drawing. In [Drawing](../src/shared/Diagram.tsx), `use_case_all` passes a null domain to `UseCaseDiagramViewer` and `use_case` passes a domain identifier. Both share the same layout, cards, filters and interactions. An additional lifecycle of an order or payment needs only the corresponding graph data and a new selection.

A diagram with different objects and layout rules may need its own family. Follow the invitation lifecycle below as a working example. For each step, add the equivalent for the new family while leaving unrelated renderers alone.

## 1. Give the drawing a typed scope

Add a variant to [DiagramSelection](../src/model/diagramSelection.ts). Use stable graph identifiers for objects, ports and relationships. Keep translated names for display. The invitation example selects one status field on one entity.

```ts
import type { DiagramSelection } from "gnomon-graph-viewer";

const entity = "maxitor.core.entities.InvitationCoreEntity";
const scope = {
  kind: "lifecycle_fsm",
  host_entity_interchange_id: entity,
  lifecycle_graph_node_id: entity + ":lifecycle:status",
} satisfies DiagramSelection;
```

The host puts this scope in a `DiagramInput` with a source, revision selection, instance, region and generation. Extend `validate` and the `allowed` table in [the contract](../src/contract.ts). Reject incomplete scopes before calling the reader.

## 2. Supply only the data the drawing needs

1. Reuse an existing payload when it describes the data. Otherwise add the typed result under `src/model` and export it from [the entry](../src/index.ts). The [lifecycle payload](../src/model/lifecycleFiniteAutomaton.ts) describes states, initial keys and transitions.
2. For a new operation add its query and result to `Reads`. Grant it to the relevant scopes. Mark reads that require a pair in `paired`. The lifecycle operation is also used for card previews, which explains its presence in `shared`. Most new operations belong only to their own family.
3. Add the typed call to [drawingReads](../src/shared/reads.ts). For example, `fetchLifecycleFiniteAutomaton(id, side)` requests `lifecycle` for that ID and side. Keep host network access, authorization and revision resolution in the host's `DiagramReader`. In the Maxitor viewer the implementation is `client/src/api/diagramReader.ts`. Update each consumer's reader when it adopts the release.
4. In [loadLifecycleDiff](../src/lib/lifecycleDiff.ts), the sidebar tells the drawing which revisions contain this field. It reads only those sides and matches transitions by ID. Preserve A → B order, even if the user reverses the pair. Treat a missing object on one side separately from a denied read.

## 3. Draw and integrate

Create a family directory under `src`. Keep transformations separate from React so a small fixture can test layout and counts. [LifecycleFsmViewer](../src/lifecycle/LifecycleFsmViewer.tsx) uses the common loader and shell, builds [DOT](../src/lib/buildLifecycleFsmDotSource.ts) and loads Graphviz on demand. It draws an entry arrow, the transition from `sent` to `accepted` and exit arrows. The helper arrows never count as changed graph relationships.

Add the matching branch to `Drawing` in [Diagram.tsx](../src/shared/Diagram.tsx). Bind the component to its own scope, workspace and drawing surface. Reuse the production controls, icons and change rows. Keep filters and camera state local to the intended view. Provide stable targets for selection and Follow. Cancel obsolete reads, release resources on close and test two regions together.

Expose a new route or sidebar choice only in hosts that need it. The host owns saved links, navigation, permission checks and rooms. A plugin that already has the needed data can serve it from its own reader.

## 4. Verify and release

Start with the [invitation example](examples/families.tsx) and its [executable checks](examples/guide.test.tsx). In the source checkout, run the existing fixture and contract tests from the package directory.

```sh
npm test -- tests/lifecycle.test.ts tests/contract.test.ts
```

Expect both Dot directions to contain the same entry and outcomes. The marked example counts one added transition, one changed state and zero removals. A released region discards late results. A host command emits no user gesture.

For a new family add the equivalent fixture and browser journey. Cover an empty result, denial, a retry, a saved link, One, Diff and both halves of a comparison at desktop and phone widths. Check the actual worker or asset when one is needed. Run the package checks and the host's existing journeys.

Update the [API reference](api.md) and extend the example and coverage checks for each new operation and option. Choose a compatible release version and update the package metadata and lock together. Run `node scripts/release.mjs --write` in the package directory. Review the manifest and the printed identity before updating the consuming application's external pin. Follow the [upgrade and rollback procedure](setup.md#change-one-consumer). Verify it with the command in the [package overview](../README.md), rebuild the consumer and open its saved link. Each plugin adopts the new version independently.
