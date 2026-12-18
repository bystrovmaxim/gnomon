# Contract · Drawing package v1

[Plan](../plan.md) · [Data model](../data-model.md) · [Panel adapter](panel.md)

## Public boundary

`gnomon-graph-viewer` exports the typed drawing, reader contracts, notification types, tools and release metadata. `gnomon-graph-viewer/panel` binds them to Maxitor. The drawing entry has no dependency on Next.js, an application router, an HTTP client, a room connection or a global application store. Use one host React runtime. Keep engine imports behind the family entry points.

The following names define the planned TypeScript surface. The family type maps each read tag to the current request and result shape. Bind these types to the actual viewer response fixtures before extraction. Do not introduce a second serialized graph format.

| Item | Required behavior |
| --- | --- |
| `Diagram` | Render inside the supplied region. Inputs are `input`, `read`, `onNotice` and the camera binding. The host may supply initial settings and selection. Defaults are the existing family settings, no selection and fit after first nonzero size. |
| `DiagramInput` | Version 1, instance and region keys, source key, family, typed scope, permitted initial values, revision selection and refresh generation. One, Diff and split are explicit variants. In split each instance identifies its own side. |
| `read(request, signal)` | Typed request for a permitted family operation, revision or ordered pair and scope. Return a typed result or failure. Cancellation and generation checks apply even to synchronous caches. No URL, method name, file path or credential in the public query. |
| `DiagramHandle` | Apply an authorized frame, settings, focus or selection silently. Locate a visible occurrence, hit-test a point, fit, retry a failed operation and release the instance. Return unavailable for a hidden or missing target. Unmount performs idempotent release. |
| `tools` | Current family descriptors, availability, production glyphs, labels, active state and supported commands. Derive from data, mode and permissions. No tool registration or per-plugin replacement API. |
| `onNotice` | A discriminated result for state, selection, deliberate clear, local view change, requested detail or navigation, counts, visible bounds and failure. Include live instance and input identity. A read result is never a user gesture. |
| `release` | Exact package version, public contract major and digest of the canonical source and asset set. Use the [release manifest](delivery.md) to avoid a digest of itself. |

### Selection example

For the same `InvitationCoreEntity` and `UserCoreEntity`, selecting the field `accepted_user` in the later half and clearing it produces the following selection stream. The example shortens the revision and type names for display. Runtime values use full IDs.

```text
selected  diagram_a/detail  maxitor  erd  OrganizationDomain  a438beaa  after  InvitationCoreEntity.entity_relation.accepted_user
cleared   diagram_a/detail  maxitor  erd  OrganizationDomain  a438beaa  after
```

A relationship carries its native ID, endpoints, field or port and occurrence. Include the ordered pair in comparison context. Preserve the origin of a removed element in Diff. Repainting, receiving a frame, focus changes, a failed card read and replacing data produce zero extra selection notifications. A deliberate blank click can clear selection. A drag, cancelled press or remote click cannot.

## Reads and visual invariants

All families retain the existing sidebar, scope selection, permitted element details and applicable cross-navigation. Keep the present call count and progressive boundaries. The viewer adapter maps reads to its existing clients. The fixture adapter maps the same requests to [private test reads](fixtures.md).

| Family | Input and incremental work | Preserve |
| --- | --- | --- |
| Full map | Overview, ordered areas and level 2 or 3 reads on demand, union overview and areas for comparison, ordered map changes | Existing Sigma camera projection, WebGL layers, label and overlay behavior, culling, thresholds, retained view and eviction limits, palette, kind and area controls. No eager area sweep. |
| ERD | Domain list, entity batches for whole system or selected domains, neighbor flags, fields, relations, resource frames and storage knowledge | Logical and physical grouping for `gv-dot-lr`, `gv-dot-tb`, `gv-neato`, `gv-fdp` and `gv-circo`. Keep folds, boundary nodes, copies, field ports, post-pass, repaint and missing-storage semantics. |
| Use cases | System and domain use-case reads, actors, actions, neighbors and directed links | Dot LR and TB, Neato and FDP, one-hop visibility, actor asset and direction. |
| Lifecycle | Entity, status field, states, initial keys, transitions, exits and outcomes | Dot LR and TB, original labels and directions. Keep auxiliary arrows out of the change count where excluded today. |
| Events | Domain, action or event root, fields, properties, `holds` and `emits` connections and method keys | Current ports, expansion, filters and counts. No stepper where the existing diagram has none. |

For comparisons preserve before and after values, changed-inside results, stable order, filtered steps, side picking, before-only positions, counts and detail origins. Keep the production marks for all change kinds, including zero rows. Validate one-side, reverse and identical inputs independently. The viewer keeps its current URL, keyboard and settings behavior.

## Cost, safety and lifetime

- Move current algorithms intact. Preserve worker isolation, existing Graphviz initialization and fresh FDP layout behavior. Style-only changes must avoid an extra layout. Keep the worker, fonts, actor SVG, shaders and WASM resolvable in Vite and packaged Next builds.
- Scope CSS, portals, SVG definitions, markers, clipping IDs and hit regions to each instance. Use collision-free local prefixes. Keep semantic IDs independent of rendering prefixes. Escape untrusted strings before DOT and SVG generation. Only render expected drawing primitives. No active content, external links or network loads from supplied labels.
- Register pointer, keyboard and resize handlers only for the live region. Preserve keyboard access, focus indication, accessible names, production glyphs and the host's page controls. Wait for valid dimensions and reproject after resize.
- Fence caches, renders, worker responses and scheduled callbacks with the ticket from the [data model](../data-model.md). Cancel pending work on replacement. On close release observers, handlers, timers, animation frames, worker ownership, canvas resources, retained views and anchors. Late results cannot notify.

## Outcomes

| Result | Host behavior |
| --- | --- |
| Loading, ready, empty | Indicate progress, show usable content or allow a filter reset. Zero visible results is a successful read. |
| Invalid input, unsupported version or operation | Identify the failing field or read kind without its protected value. Correct the input or choose a compatible release. |
| Denied or revoked | Purge the affected scope, including details and historical values. Require an authorized replacement. |
| Read failed | Offer a retry for the failed operation. Never fall back to another source or side. |
| Resource unavailable or drawing failed | Keep host controls and sibling drawings available. Retry after restoring the asset, worker, WebGL context or compatible input. |
| Aborted or superseded | Discard silently. |

A failure reports a stable category, family, operation and retry disposition. Do not include raw responses, private labels, addresses, stack traces or access tokens in diagnostics.
