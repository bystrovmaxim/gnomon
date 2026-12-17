# Contract · Two read-only Maxitor examples

[Plan](../plan.md) · [Drawing API](viewer.md) · [Panel](panel.md) · [Delivery](delivery.md)

Diagrams A and B are temporary test packages. When the real diagram plugins are available, move the installation, independent library, permission and collaboration checks to those consumers. Then remove A and B from the demo marketplace and the repository. Keep the production drawing library independent of both examples.

## Plugin identities and privileges

| Package | Passport ID | Short name | Marketplace label |
| --- | --- | --- | --- |
| `maxitor-plugin-diagram-a` | `io.github.bystrovmaxim.diagram-a` | `diagram_a` | Diagrams A |
| `maxitor-plugin-diagram-b` | `io.github.bystrovmaxim.diagram-b` | `diagram_b` | Diagrams B |

Use two standard SDK 2 packages, separate `maxitor.plugins` entry points, passport format 5, navigation format 4 and history format 2. Both packages expose the same read-only views in the native Applications and Domains tree and the same two revisions. Each selected view opens a single diagram page. Use the [plugin template](../../../packages/maxitor-plugin-template) and its normal discovery, health, frontend validation and wheel checks. Neither plugin depends on the other. No application database, public event offer, subscription or business extension is required.

An administrator installs each plugin separately. Every active organization member, including an administrator, can open either revision and compare them once enabled. No per-revision setting is added to the demo. Restrict data only in the automated negative scenarios.

## Demo package identity

Apply this check only to Diagrams A and Diagrams B in the [local demo setup](../../../scripts/core_stand_events.py). Verify both wheels against their [approved release inputs](delivery.md#release-inputs-and-checks) before submitting either. Compare each public catalog entry by exact package name, plugin version and the stored SHA-256 of the whole wheel. The library and snapshot digests identify different inputs.

| Existing public entry | Demo setup |
| --- | --- |
| No matching name and version | Submit the verified wheel once through `add-wheel`. Keep earlier versions and installations intact. |
| Same name, version and SHA-256 | Reuse the entry. Allow a pending installer check to finish. Count the offer as available only when active. |
| Same name and version, different SHA-256 | Stop before publication. Identify the package, version and conflicting hashes. Require a new plugin version for changed bytes. Preserve existing offers and installations. |

Repeat setup before manual installation and verify the same two active offers and zero automatic installs. Keep the existing Notes and Event Log workflow, installer and marketplace UI unchanged.

## Page ownership

Each plugin follows the [standard layout](../../../packages/maxitor-plugin-event-log/web/app/layout.tsx) and the [SDK frontend check](../../../packages/maxitor-plugin-sdk/src/maxitor_plugin_sdk/frontend.py).

1. The plugin's `web/app/layout.tsx` renders one `PanelDocument` per frame with `build` set to the plugin version. Its `web/app/[org]/page.tsx` renders one `PanelPage` directly or through a sibling component it imports directly. Keep the existing SDK check unchanged.
2. The plugin composes the page. It connects the selected tree route, authorized readers and native history to the example. The `gnomon-graph-viewer/panel` adapter supplies the drawing, canvas bindings and typed controls and handlers for the standard `PanelPage` slots. It renders neither page wrapper. Maxitor retains its [native controls, camera, history and Follow](panel.md).
3. Verify one document, one page and one set of controls in each frame in One, Diff and Side by side. Two diagrams in one frame share that page. Only the active region supplies tools and publishes frames. Moving focus switches the bindings without resetting either diagram.

## Fixed input

The sole source is `packages/maxitor/maxitor-web/graph.json` in the commits below. Hash the exact git blob bytes before parsing. Both plugin packages must carry the same prepared data digest across all library builds.

| Point | Commit | SHA-256 | Effective UTC |
| --- | --- | --- | --- |
| A · earlier | `ed08652af9b75876c76ade18638f2253a3070126` | `ffea872f59a6898a77c981b78c996eed5eeb41d5f9694c4b793922ee51977689` | `2026-12-15T12:33:38.000000Z` |
| B · later | `a438beaa427d452da370222c35a4da4901ad451b` | `cffe71915d9550c1d742349ae2ae95bd83f1ec5016de98c706357988a5aa5e77` | `2026-12-17T10:28:04.000000Z` |

Use an author-only fixture test to read the two pins, verify the graphs with the existing schema checks and serve both through a single temporary [history port](../../../packages/maxitor/maxitor-web/tests/fixtures/stand_in_port.py). Use [the viewer test client](../../../packages/maxitor/maxitor-web/tests/history_fixtures.py), isolated DuckDB entries, the real comparison engine and an empty private map cache. Pin the reference toolchain including `sfdp`. Wait for ready overviews and every required area. Fail on missing or failed areas.

Capture typed results once under `tests/shared_diagrams`. Remove credentials, transport addresses, temporary keys and volatile metadata. Preserve native IDs, geometry and semantic order. Include only the prepared test resources and their manifest in backend package data, outside `web` and `public`. This is test material derived from git. Service graph history remains solely in git. No manual graph edits, new graph history store, public exporter or runtime dependency on git, DuckDB preparation, Graphviz binaries or the viewer server.

### Required coverage of the capture

| Read group | Existing operations to exercise |
| --- | --- |
| Navigation and data | Sidebar, domain and kind lists, system and per-domain entity batches, one-hop options, resource frames and element cards |
| Family data | System and domain use cases, lifecycle finite automaton, event explorer with supported roots and expansions |
| Progressive map | Overview and all reachable area and detail levels for each revision and supported union. Serve only requested chunks. |
| Comparison | Ordered compare and compare-element, changed-inside, before and after details, union positions and ordered map changes |

Use native response fixtures as conformance tests. Validate both ordered pairs and each equal-revision case. When two times resolve to the same snapshot the comparison has zero changes. Never manufacture an extra revision. Exercise the additional rename in Story 1 with a test-only in-memory input preserving the `InvitationCoreEntity` ID. Neither shipped fixture changes.

## Read contract through the normal plugin gateway

Use the prefix `/p/<plugin>/api/<organization>/`. Authorize before resolving data. Keep each route a thin SDK adapter to a typed AOA action. Read immutable resources via an injected controller keyed by the closed set of operations. Do not accept arbitrary URLs, filesystem paths, SQL, graph uploads or unbounded input lists.

| Request relative to the plugin API | Authorized result | Failure |
| --- | --- | --- |
| `GET history/list_diagram_milestones` with `from_at` and `to_at` | Native [history](../../../docs/plugins/history.md) response with permitted milestones in range. Only two revision markers exist. | No hidden date, count, title or comparison mode for an unavailable revision. |
| `GET diagram` with a typed operation, family, scoped key, moment and optional comparison moment | The requested authorized fragment with revision identity. Resolve every named side before reading a pair. | Reject malformed or unsupported operations. Distinguish missing data, denial and a transient failure. |
| `GET detail` with the target, scope, pane and moment | Current reader's permitted element or connection details for the indicated origin. | No automatic cross-side or cross-source fallback. |
| `GET follow-contract` | `{"version":1}` according to the existing contract. | No implicit grant. |
| `GET follow-anchor` with page, anchor and moment | `{"readable":true}` only for an exact authorized target. Resolve scope from the anchor index without requiring a query string. | Return unreadable for unknown or forbidden records. No coordinates or record values on denial. |

Honor the SDK's actual parameter aliases and response envelopes. Declare the milestone action, kinds and allowed comparison modes in the native page history setup. No bars or card actions are required. Reject invalid input before lookup. Resolve A for times from A up to B, B from B onward and for Now. Earlier times have no data. Use six-digit UTC precision. Check access to the resolved snapshot without silently substituting a different one. Only offer a second side when permitted. When no comparison is permitted, leave its mode list empty and issue no read, prefetch or detail request for the other side.

### Authentication and roles

Use the [Notes authentication setup](../../../packages/maxitor-plugin-template/src/maxitor_notes/app.py) in each plugin for all five reads, including both Follow routes. Configure AOA's `JwtAuthCoordinator` with the gateway's public keys, EdDSA, issuer `maxitor`, the receiving plugin's passport ID as audience, required expiry `exp`, `session_id_claim="sid"` and the [SDK role registry](../../../packages/maxitor-plugin-sdk/src/maxitor_plugin_sdk/roles.py) (`CORE_ROLES`). Match the verified `org` claim to the organization in the path. The gateway checks current membership. The session ID correlates requests and conveys no privileges. Each read action enforces `@check_roles(MemberRole)`.

| Case | Expected result |
| --- | --- |
| Active member or administrator with `member` in the correct organization | Both revisions and comparison are available in each enabled plugin. Record permissions still apply. |
| Missing bearer, missing `sid` or `exp`, expired token, invalid signature or algorithm, wrong issuer, audience or organization | Refuse before fixture lookup. A token for A cannot authorize B. Keep authentication errors generic. |
| Former member, nonmember or service without `member` | No diagram reads, historical details or shared locations. |
| Otherwise valid test JWT containing `member` or `service` plus `plugin-installer` | Preserve the registered role only. The member retains ordinary reads. The service gains no member access. Neither receives installer authority. |

Keep the mixed-claim check at the receiving plugin. Reuse the [existing token checks](../../../packages/maxitor/maxitor-core/tests/test_plugins_tokens.py) for issuance. Under [rule 57](../../../.specify/memory/constitution.md#authentication), only trusted installer code can grant `InstallerRole`. No plugin or browser acquires installer credentials.

### Access to diagram data

Scope reads to that installation. Use the moment selected by Maxitor on first load. Never preload a second revision just because the wheel contains both. Disable shared response caching. Test fabricated IDs, wrong organization, a logged-out caller, a former member, a restricted comparison and access loss during a pending read. The existing core checks both participants. Require the correct authorized side for split and validate all applicable origins for Diff. Clear stale locations, cards and cached data on a denial. See [panel behavior](panel.md).

#### Access to revision A only

Use a restricted reader only in automated tests. Run the two checks separately in each plugin.

1. Start in One at [revision A's date](#fixed-input) through Maxitor's native history. For a range covering both dates, history returns only A. Comparison is unavailable. Pan, zoom and select an object in the diagram. From the first load through selection, expect zero diagram, detail or prefetch requests for B.
2. Open a direct link to revision B with the same permissions. Expect denial with no protected data and no fallback to A. The same access rule applies to Now because it resolves to B.

### Follow actions in each package

Maintain both action modules under `tests/shared_diagrams/plugin/actions/`. Stage them into the `actions/` directory of both `maxitor_diagram_a` and `maxitor_diagram_b` before discovery and packaging. Each module owns its action and its typed Params and Result. Each plugin registers the two routes separately in its own `app.py`.

| Route | Action | Module |
| --- | --- | --- |
| `GET follow-contract` | `FollowContractAction` | `follow_contract_action.py` |
| `GET follow-anchor` | `ReadFollowAnchorAction` | `read_follow_anchor_action.py` |

### Follow in Diff

Both plugins keep the existing Follow v1 wire format. The [core](../../../packages/maxitor/maxitor-core/maxitor/core/presence/shared_anchors.py) can ask about the displayed moment first, then the other moment, and accepts the first positive answer. Each plugin must decide access to the entire comparison on **every** probe, even when the object ID exists in both revisions.

1. During fixture preparation, index each Diff anchor by its opaque token. In the semantic target key include the Diff mode, the ordered pair of resolved revision IDs and the origin of the displayed value (`before`, `after` or `both`), along with the exact object or edge and occurrence. Use the [normal panel anchor format](panel.md#object-positions-and-permission). Keep geometry and permissions out of the token. A reversed pair, a different origin and a single view have distinct keys.
2. On `GET follow-anchor` resolve the page, token and requested moment against the private index. Now uses the current snapshot. Reject unknown, ambiguous, mismatched or stale targets. The token identifies a target and confers no access. Never trust a client-supplied pair or a bare object ID as evidence of permission.
3. For the caller of each probe, require access to **both revisions** and the exact displayed value at its origin. An added object can exist only on the after side and a removed object only on the before side. Validate the corresponding side for each. For a combined value validate both origins. The core performs these checks separately for the leader and follower.
4. Reapply these rules when reading a shared detail for its recipient. If either revision is forbidden, return `readable: false` for every probe, even for a known ID on the permitted side. On a readable page, keep Follow active and withhold the unavailable Diff without substituting a single revision. Suppress the denied target's pointer, click, focus, selection and card without falling back to background coordinates. On revocation immediately remove protected content and discard pending results.

In automated tests, point at two different values of a shared ID. A reader with both grants sees the exact value selected. A reader with access to only one revision may open that revision independently in One. Neither one-sided access nor loss of both grants permits a Diff. Keep the existing per-pane checks in Side by side. All active members in the demo retain both grants.

## Evidence

Install each wheel alone. Verify both routes and confirm that the service graph contains both actions under that plugin's own namespace and no actions from the other plugin.

Run both examples with viewer traffic denied and the viewer server stopped. Save request counts, authorized result hashes and selection identities without sensitive content. Compare all five families with the reference. Test that no raw revision or private index appears in the web bundle, a public route or a denied response.
