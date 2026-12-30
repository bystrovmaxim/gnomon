# Interface contract · A single live catalog

[Requirements](../spec.md#functional-requirements) · [Data model](../data-model.md) · [Checks](../quickstart.md)

## Entry points

| Surface | Observable behavior |
| --- | --- |
| Guide | The index links to `/design-system` at the local and configured test stand origins. Each group links to its fragment. An entry has a stable deep link such as `/design-system#page-controls/choice-filter`. Reload and Back retain an addressable subject. |
| Maxitor | The account menu offers **Design system** to every signed-in role on desktop and phone. A normal document link opens exactly the same catalog without passing workspace context. It remains reachable with a long list of organizations and by keyboard. |
| Public document | A fresh visitor can try every example. The signed-in case uses the same public content. Unknown fragments return to the index. No login, organization choice, installed plugin or live API is required. |
| Panel document | `/design-system/examples/<id>` accepts only known fixture IDs. A direct visit uses the same demo data. Unknown IDs return a local 404. No input selects a tenant, server, graph URL or file. |

Place the menu entry outside invitation, operator and administrator conditions. Preserve inert Follow previews. The [organization chooser](../../../packages/maxitor/maxitor-core/web/app/%28core%29/w/page.tsx) can redirect an account without membership to `/new`. Cover that signed-in path in the proposed avatar treatment and review it with the maintainer. Reuse the account menu presentation without inventing an organization or changing the landing decision.

## Data boundary

1. Load a dedicated catalog root, production tokens and the relevant scoped styles. Keep the workspace, sign-in root, cookie banner, live account actions, presence, polling and plugin gateway out of the examples.
2. After the existing proxy refusals and gateway routing, handle only GET and HEAD on `/design-system` and `/design-system/examples/<id>` before `keepSession`. Match one ID segment and check the fixture list. Cover document, iframe and React Server Component (RSC) reads. Headers and query parameters cannot extend this exception. Preserve all other routes, methods and session policy. Serve assets as build resources.
3. Render a real frame with sample account, tree, presence, timeline and content inputs. Route callbacks to the sample state. Opening a menu or following an example link cannot register, sign out, invite, open a real workspace or prefetch its data. Discard external targets and unknown messages.
4. Use the real panel protocol for framed pages. Limit its owner, base and paths to the demo host. Keep origin, source and shape checks. Handle navigation, Now, comparison and open requests inside the example. Do not mount live Follow, draft recovery or an account session. Keep persisted preferences out of the read and write paths.
5. Seed recognizable browser preferences and two distinct identities. Verify identical demo output with and without a session, zero access to those stored values, no application data requests or sockets and unchanged organization state.
6. With a session due for renewal, open the catalog, its embedded example and the example's direct link. Change a filter inside the iframe and the moment in its host so `PanelProvider` calls `router.replace`. Verify zero server-side renewals and no cookie changes for these reads, including RSC, and for an unknown ID. The same session must still renew on an ordinary authenticated page.

## Coverage by group

Each entry exposes the production name and source, owner, purpose, permitted uses, placement, supported interactions, states and a direct way to try them on both sizes. All variants use the owner's code and styles. The following exercises establish minimum coverage. The phase 1 inventory supplies the complete list.

| Group ID | Demonstrations and observations |
| --- | --- |
| `foundations` | Read production colors, people and kind palettes, text sizes, spacing, radii, shadows and stacking values. Show each in its actual context, including overlapping surfaces. |
| `frame` | Use organization, path, moment and presence slots. Expand and collapse real tree nodes, navigate with the head, reach the foot and dismiss the phone drawer. Verify long labels and focus return. |
| `time` | Try Now, previous and next, boundaries, bars, milestones and their cards. Switch One, Diff and Side by side. Open the change count, choose an item and step through changes. Exercise phone A/B selection. |
| `page-controls` | Use the canvas, choice, text, range, date and date range filters, status, person and domain markers, layers, zoom, fit, sections, actions, dialogs, sheets and empty results. Keep unavailable signs visible through `changeFilterRows`. |
| `content` | Exercise card headers and tools, list and table content, warnings, added, changed, deleted and struck-through content. Test long content and the applicable loading, empty, retry, denied and read-only states. |
| `placement` | Show the core top row, upper-left filters, lower-left toolbar and upper-right page actions. When comparing, the stepper takes that corner only after actions leave it. Verify the phone arrangement, touch keyboard and nested overlays. |

Put all sample content on the shared `MaxitorCanvas` within `PanelPage`. This includes foundation tokens, filtered and empty results, notices, cards, tables and lists. Keep the shell, menus and dialogs in screen coordinates. The diagram panel and standalone viewer already own their respective cameras. Never add a second canvas around them. Each content region has one visible field of dots that follows its camera on pan and zoom. An unmounted region retains its frame background. Test with adjacent regions and with the panel hidden. Shared styling uses scoped `mx-` classes and token values. Verify that sign-in, frame, scale, panel and renderer styles leave one another's controls intact.

## Diagram contexts

Show all five families in the production page shell using `createPanelWorkspace`, `DiagramPanel`, `useDiagramControls` and `useDiagramPage` from `gnomon-graph-viewer/panel`. The diagram supplies its projected canvas. For controls that differ in the standalone viewer, also render `Diagram` from `gnomon-graph-viewer` with an in-memory workspace. On the viewer map, use `HiddenMark` to explain why an enabled row is hidden and reveal it. Keep one entry ID for each shared implementation across hosts.

Load drawings on demand. Examples of both hosts use a local typed reader for details, comparisons and failure states. Isolate each region and cancel reads on unmount. Under `next start` with an isolated API, verify that sign-in, a regular workspace and the catalog index download no diagram workers or fixtures. After leaving an example, its workers, listeners and timers are gone.

| Context | Evidence to collect from the running host and catalog |
| --- | --- |
| Map | Domains, Node types, Changes, paint, selection, hover cards, zoom, fit and the ERD shortcut when WebGL is unavailable |
| ERD | Domain and kind filters, Boundary in Logical, Resources in Physical, tables, fields, relationships, layout presets and worker, folding and 1-hop where available |
| Use cases | Domains, actions and roles, labels and change details, Boundary and folding, Dot directions, Neato and FDP with Boundary off, 1-hop for a single domain |
| Lifecycles | Choose the entity in the host, filter state types in Elements, switch Dot directions and inspect state and transition changes |
| Events | Start from Domains, Events or Actions, switch Dot directions, expand ports, close every port and follow emitter and domain links |

Inventory the actual controls and supported variants before drawing the mockup. Preserve the existing viewer and installed plugin behavior. A diagram opening in the catalog does not require either test plugin.

## Approval boundary

This contract specifies interactions and ownership. The layout, navigation treatment, menu presentation and any new element go to the maintainer as interactive desktop and phone proposals. Record the approved design before implementing the screen. Obtain separate acceptance of the running catalog and revisit affected states after visible corrections.

If a new element is approved before the catalog host exists, register and test its isolated production example first. The host reuses that `exampleId` and renderer binding.
