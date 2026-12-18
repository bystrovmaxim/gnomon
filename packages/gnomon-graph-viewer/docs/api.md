# Drawing API · contract 1

[Setup and examples](setup.md) · [Maxitor bindings](maxitor.md) · [Adding a family](adding-a-diagram.md)

The [root entry](../src/index.ts) supplies the drawing and its types. Use the [panel entry](../src/panel/index.ts) for a Maxitor plugin. It also exports the [workspace entry](../src/panel.ts) used by the viewer. The package exposes `./source/*` for the viewer's existing internal imports. Those paths follow the exact source release and can change between releases. Use the three named entries in new consumers.

## Start a drawing

`release` is a frozen object with `name`, `version`, `contract` and `sha256`. Check the release at build time. A field displayed by the browser cannot authorize a package or a read.

Pass `DiagramProps` to `Diagram`. Both `input` and `read` are required. The component draws into a sized parent. All other props are optional.

| Prop | Initial behaviour and result |
| --- | --- |
| `input` | Supply an immutable `DiagramInput`. A different serialized input starts another mount. Change `generation` when the data or authority changes behind the same identity. |
| `read` | Supply a `DiagramReader` bound to this source and authority. The mount captures it. |
| `workspace` | Omit to create private state. With an external workspace, initialize its state yourself and keep its lifetime within the authorized page. |
| `settings` | An initial `Settings` record for a private workspace. Missing keys use the table below. Apply subsequent changes through the handle. |
| `selection` | An initial `Target` for a private workspace. Defaults to no selection and takes precedence over the settings key. |
| `onNotice` | Optional callback for observations. No listener or outbound transport is installed by default. |
| `camera` | Receives a live surface and then `null` on detach. A panel binds its own camera. |
| `onOpen` | Receives a requested destination. Without a callback, the host stays on its current route. |
| `onOpenErd` | Optional map shortcut to the host's ERD route. |
| `ref` | Optional React ref to the imperative handle while mounted. |

The [input validator](../src/contract.ts) `validate` returns normally for a supported input. It throws the offending key before a read. Supply `version` 1, nonblank `instance` (host instance), `region` (drawing slot) and `source` (opaque host key), a nonnegative safe integer `generation`, a `scope` and `revisions`. Keep the two slots of a page distinct. All fields are required.

`Revisions` takes one of three forms. Use `one` with a nonempty `revision`, `diff` with `before` and `after`, or `split` with both keys and `side` equal to `a` or `b`. The host resolves revision keys, including `now`. Side a always means before. Equal keys and reversed chronological order are valid.

## Choose a family

The [selection union](../src/model/diagramSelection.ts) `DiagramSelection` identifies a drawing. Domain qualifiers are stable graph names. The library does not infer access from a qualifier.

| Scope kind | Required fields and family reads |
| --- | --- |
| `interchange_graph` | Map of the graph. Start with `overview` and fetch `area` as needed. `changes` supplies comparison targets. |
| `erd` | Provide `qualifier` as a domain name or explicitly `null` for all domains. Uses `domains`, `entities` and `kinds`. |
| `use_case` | Provide `domain_qualifier` for one domain. Uses `domains`, `useCases` and, when comparing, `inside`. |
| `use_case_all` | Same reads with all domains. |
| `events` | Provide `domain_qualifier`. Start at that domain's events port. Uses `events`. |
| `events_all` | Same data with the application-wide starting view. |
| `lifecycle_fsm` | Provide `lifecycle_graph_node_id` for the field and `host_entity_interchange_id` for its owner. Uses the shared lifecycle read. |

## Serve reads

`Operation` is the name of a read. For a key K, `RequestFor` carries the exact input, `kind` and read-only `query`. A `DiagramReader` receives the request, an abort signal and an optional `waiting` callback. Resolve its promise with `ResultFor` for that K. `Readers` is the equivalent keyed table of functions taking query, signal and optional waiting callback. The [viewer adapter](../src/shared/reads.ts) reports map preparation through the callback. Stop work on abort. Reject unauthorized requests at the server before reading any records.

The first five operations are shared across scopes, including detail and preview reads. Other operations are restricted to the families above. A single revision accepts only side b when a side is present. In a pair the map can request `union`. The adapter defaults ordinary side reads to b and map reads to union in a pair. A pair-only read requires Diff or Side by side.

| Operation | Query | Resolved value |
| --- | --- | --- |
| `sidebar` | side | `SidebarPayload` with the navigation tree. |
| `lifecycle` | side, id of lifecycle field | `LifecycleFiniteAutomatonPayload`. |
| `card` | id, optional side | `ElementCardRead` or `null` for an absent record. The plugin reader uses the current split side if omitted, otherwise b. |
| `compare` | empty, pair only | `CompareResult` for both revisions. |
| `differences` | kind node or edge, id, pair only | `CompareElementResult` for one element. |
| `domains` | side | `DomainQualnamesPayload`. |
| `entities` | side, domains array, boolean `oneHop` | `ErdDomainsBatchPayload`. |
| `kinds` | side | `EntityKindsPayload`. |
| `useCases` | side, domain name or null | `DomainUseCaseDiagramPayload`. |
| `inside` | empty, pair only | `ChangedInside` keyed by action. |
| `events` | side | `EventsExplorerPayload`. Unwrap the host's events_explorer field. |
| `overview` | side including union for pairs | `MapOverview`. |
| `area` | same side, area ID, level 2 or 3 | `MapDetail`. |
| `changes` | empty, pair only | Array of `MapChange`. |

### Payload reference

Use the linked types for field names, tuple positions and optional fields. Preserve stable IDs, source order and endpoint identity across reads.

- [Navigation](../src/model/sidebar.ts) groups `NodeRow` items by parent, label and optional ordinal. `SidebarPayload` separates applications, domains and their drawings. It can carry a fingerprint. `SidebarGroupedMaps` indexes those lists by parent. A row can identify its host or the only side containing it.
- [ERD](../src/model/erd.ts) provides `DomainInfoRow` names, labels and colors in `DomainQualnamesPayload` and `EntityKindRow` labels in `EntityKindsPayload`. Each `ErdDomainPayload` has entities and relations. `ErdDomainsBatchPayload` adds cross-domain relations, optional `ErdResourceRow` data and storage knowledge. Without a known placement the viewer uses the logical view.
- [Use cases](../src/model/domainUseCaseDiagram.ts) combine a `DomainUseCaseDomainWire` with `DomainUseCaseActionWire` and `DomainUseCaseRoleWire` nodes. Each `DomainUseCaseEdgeWire` refers to existing endpoints. `DomainUseCaseEdgeKind` distinguishes action and role generalization, association, include, extend and dependency.
- [Events](../src/model/eventsExplorer.ts) join `ExplorerDomainWire`, `ExplorerActionWire` and `ExplorerEventWire` by ID. Each `ExplorerFieldWire` describes a field. `ExplorerHoldWire` connects vocabulary to events. `ExplorerEmitWire` identifies the action, method and event.
- [Lifecycle](../src/model/lifecycleFiniteAutomaton.ts) carries field and class names, initial keys, `LifecycleFsmStateWire` rows with unique keys and `LifecycleFsmTransitionWire` edges between those keys. A `LifecycleFsmArrow` marks a synthetic entry or exit in Diff. Only real states and transitions count.
- [Map](../src/model/map.ts) starts with `MapOverview` in laying-out or ready state. Each `MapArea` has finite coordinates and a nonnegative radius. A `MapSketch` contains aggregated `MapSketchCell` tuples. `MapBundle` groups links between areas. `MapDetail` contains `MapNode` and `MapLink` items, including links across areas. `MapMark` excludes unchanged items. A `MapChange` names a changed item and its `MapChangeEnd` tuples. The model's `comparesTwo` declaration is re-exported through a type-only star. For a runtime comparison check whether links_changed is present and non-null, including zero.
- [Comparison](../src/model/compare.ts) uses `DiffStatus` values added, removed, changed and unchanged. `DiffCounts` has the three changed totals. `CompareResult` carries node and edge counts and sparse status maps. Missing IDs are unchanged. `CompareElementResult` lists `ElementDifference` paths with optional before and after values. `ChangedInside` groups `ChangedPart` entries. `ElementCardRead` identifies the item and may include a description, a lifecycle or vocabulary membership.

## Settings and defaults

These are local page keys. Use the panel controls when the host owns the address. The drawing applies fallbacks on the first read of an unset key. Layout, physical layout and rank direction can have a `_a` or `_b` suffix in a split view. A missing domain selection and a deliberate empty selection are distinct.

| Key | Default | Meaning and alternatives |
| --- | --- | --- |
| `selected` | `null` | No selected element. |
| `domains` | `null` | No domain restriction. Otherwise use domain IDs. |
| `disabled_domains`, `disabled_node_types` | `[]` | Hide no map domains or types. |
| `disabled_entities`, `disabled_kinds`, `disabled_changes` | `[]` | Start with all available items, kinds and change statuses. |
| `one_hop`, `boundary` | `true` | Include direct neighbours where supported and show domain frames. |
| `boundaries_folded` | `false` | Start with use case boundaries expanded. |
| `boundaries_except` | `[]` | Domain IDs whose folded state is inverted. |
| `model` | `logical` | Switch to physical when placement data permits. |
| `disabled_resources`, `folded_contours` | `[]` | Start with all resources shown and expanded. |
| `layout`, `physical_layout` | `gv-dot-lr` | ERD layouts also accept gv-dot-tb, gv-neato, gv-fdp and gv-circo. Each view remembers its own. |
| `fields_collapsed`, `physical_fields_collapsed` | `false` | Show table fields in both views. |
| `fields_except`, `physical_fields_except` | `[]` | Tables whose fold state is inverted. |
| `layout` | `dot_lr` | Use cases and events also support dot_tb. Use cases add neato and fdp. |
| `rankdir` | `LR` | Use TB for a vertical lifecycle. |
| `mode` | `domains` | Events can also start from actions or events. |
| `opened` | `[]` | No open ports in the global event view. A domain scope starts with that domain's events port open. |
| `off` | `[]` | No event filters switched off. |
| `paint` | `domains` | One normally colors by domain. ERD stores null until chosen and defaults to resources in physical One. |
| `paint_diff` | `changes` | Comparisons color by change where offered. If the requested section is unavailable the first offered one wins. |

## Commands and observations

`createRegion` takes `input`, `reader`, optional `onNotice` and optional `onCommand`. It validates and returns a `Region`. It exposes `input`, `signal`, `diffing`, `read`, `notify`, `apply` and `release`. Call `read(kind, query, waiting?)` to run a checked request. A low-level region forwards commands to its callback. A mounted `Diagram` binds them to the actual drawing. The [worked tests](examples/guide.test.tsx) show both callback directions.

A `DiagramHandle` has the following methods.

| Method | Effect |
| --- | --- |
| `apply` | Apply a `Command` silently. A `frame` restores a `SavedView` with x, y and zoom. A `focus` or `selection` takes a target or null. A `settings` command merges values. |
| `locate` | Find a target in the visible surface. Returns a DOMRect or null. |
| `hitTest` | Resolve browser client coordinates to a target or null. |
| `fit` | Fit the current drawing to its viewport. |
| `retry` | Start a fresh attempt with the current input. Change bad input first. |
| `release` | Stop reads, drop the live surface and close this mount. |

A `Target` extends `ElementRef` with optional `occurrence`, `port`, `source` and `target`. Pass the full reference for repeated objects. `tools` inspects buttons with accessible labels under a region. Each result has `label`, `available`, `active`, `glyph` and `run`. Requery after a redraw. Run only an available control.

Each `Notice` combines the original input and a `Gesture`. Discard notices for a previous mount. When a host applies a command it must avoid sending that same command back to the leader.

| Kind | Value |
| --- | --- |
| `state` | Loader reports loading, ready or empty. The canvas may still be laying out. |
| `selected`, `cleared` | Selection carries a target. An empty click clears it. Dragging cancels click selection. |
| `detail` | Target of the card detail interaction. |
| `navigate` | Requested destination scope. Check access before routing. |
| `view` | The surface supplied a saved camera position. |
| `settings` | Changed local values for a private workspace. |
| `counts` | Change totals or null. |
| `bounds` | Positive width and height after resize. |
| `failure` | A sanitized `Failure` with `category`, `operation` (a read or render) and a retry flag. |

### Failures and recovery

| Category | Response |
| --- | --- |
| `invalid` | Malformed input produces an alert before mounting. Correct it. Invalid read data such as a dangling lifecycle transition rejects that read and allows retry with corrected data. |
| `unsupported` | Wrong family or side, or a pair-only operation on one revision. Correct the request. No reader call, automatic retry or region shutdown. |
| `denied` | A 401, 403 or explicit denial closes the region. Drop cached content and wait for fresh authority. No retry with old credentials. |
| `read` | An ordinary reader failure can be retried. Preserve other regions. |
| `resource` | Restore the unavailable asset or service, then retry. |
| `drawing` | The React boundary caught a render error. Repair its cause and retry. |

Aborted work and a host waiting for a source (`NoSourceYetError`) do not produce a visible failure. Endpoint checks supplement the host's own response validation. For detail reads, keep a failed card local to the item. A failed primary read can replace the drawing with recovery controls.

## Panel and workspace exports

| Entry | Call and result |
| --- | --- |
| `DiagramPanel` | Accepts the drawing props with a `PanelWorkspace`. `active` defaults to true. It owns camera binding, focus, cards and the Maxitor canvas. |
| `createPanelWorkspace` | Takes a prefix, default `diagram`. Returns a page workspace with control bindings and anchors. Choose unique prefixes for independent slots. |
| `revisionsFor` | Maps the host's moment to one revision, an ordered Diff or one side of a pair. |
| `useDiagramPage` | Pass the workspace and revisions. Publishes counts and returns a stepper when entries exist in Diff or pane b. Otherwise returns undefined. |
| `useDiagramControls` | Same workspace, scope and revisions. Returns filters and bar for the active page. |
| `diagramLayers` | Takes a nonempty list of `DiagramChoice` records with value, label and scope, plus an optional selected value. Returns layers and the chosen entry. The first is the default for missing or unknown values. Empty input throws. |
| `createWorkspace` | Optional host for page settings, current page and followed screen, plus optional local settings callback. Returns a `Workspace` with isolated state, surfaces, layout and focus. `WorkspaceContext` supplies it to descendants. |
| `HalfProvider`, `useHalf` | Bind a `Half` with side and name, optionally phone mode. Read the current half or null outside the provider. |
| `DiagramSurface` | Supplies element, toDiagram, toClient, subscribe, centreOn, view and restore. Optional target projection, hit testing, location, display zoom, limits, zoom tolerance and upward y-axis describe the active renderer. See the [surface type](../src/shared/diagramSurface.ts). |
| `ElementRef`, `FocusState` | The [focus model](../src/shared/focusStore.ts) identifies a node, row, edge, table, contour or version by kind and ID. Focus records page, hover, tooltip, selection and panel state. |
