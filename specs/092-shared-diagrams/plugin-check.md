# Phase 3 · Two installed diagram plugins

[Tasks T026–T056](tasks.md#phase-3--two-small-maxitor-plugins) · [Reproduce the checks](quickstart.md#3-install-the-examples-by-hand) · [Browser response digests](plugin-reads.json)

## Initial phase 3 artifacts on 2026-12-17

| Artifact | Version | SHA-256 |
| --- | --- | --- |
| Diagrams A wheel | 1.0.0 | `1e556bb17082941595f2c2352db4ad69a917ce21aa3fea2aa310fa05d32d6336` |
| Diagrams B wheel | 1.0.0 | `09320014b9b38f227c4f3c077406cb3c82a22b16ccc3a76b15951340072ac90f` |
| Shared renderer source | 1.0.0 | `7fb3ffb8a3a975d4cfada56089ccc76d8e5c130ad3fd2ed2fc16523fa2d6b64c` |
| [Prepared fixture](../../tests/shared_diagrams/resources/manifest.json) | A, B and the four ordered pairs | `9a86f464fe1e1072c6e3ac65fc5463acd63db38dc4c118c6d75e244d66b4f543` |

A and B are separate SDK 2 packages. Each carries its own page, five read actions, service exporter, event contract and private data. The two examples share their [authoring source](../../tests/shared_diagrams/plugin) and pin the same drawing source. Neither requires a database, a business subscription or another plugin.

## Installation and access

The local stand used its own PostgreSQL database and mail outbox. Two runs of marketplace publication returned the same two active wheel hashes and zero installations. The administrator installed A alone in one organization, B alone in a second and both in a third. Both examples built with the standard offline frontend step. An earlier Python dependency download timed out. The normal runner retried successfully.

| Request as an ordinary member | Result |
| --- | --- |
| `GET /p/diagram_a/api/{organization}/follow-contract` | HTTP 200, `{"version":1}`, private and uncached |
| `GET /p/diagram_a/api/{organization}/diagram?op=lifecycle&family=lifecycle_fsm&key=maxitor.core.entities.InvitationCoreEntity:lifecycle:status` | HTTP 200 at Now, revision B. Five states, including the transition from `sent` to `accepted`. |
| Either contract in an organization the reader has never joined | HTTP 404 |
| Either contract without a session | HTTP 401 |
| Follow probe for the visible `accepted_user` edge in either package | `{"readable":true}` |

The same reads use member authorization for both packages. Signed gateway tests supplied missing, invalid, expired and mixed claims. An isolated reader could see A alone. B, Now and comparisons requiring B were denied. Replacing the two-grant check with an any-grant check in a temporary copy of A broke only the AB and BA probes for A. Restoring the original check passed all 28 fixture and access tests.

## Installed behavior

- Chromium opened all five families in both examples. The member exercised Now, the earlier revision, Diff and side by side. The initial member run counted 178 successful diagram and detail responses and zero requests to the viewer. The total varied between runs. All three runs yielded the same 33 distinct response digests. The ERD exposed separate anchors for `invited_by`, `accepted_user` and `decided_by`. Selecting the actual stroke of `accepted_user` highlighted that single relationship. Clicking empty space cleared it. Both packages recovered from a failed read through Retry.
- The gateway preserved the authorized organization for nested worker imports. Each ERD loaded a worker and returned JavaScript and CSS with their correct content types. Requests to the private snapshot and its index through the frontend failed. Both builds included the production status disk files.
- Anna led, Boris followed at a different width and Vera used a separate view. The checks covered movement, click and card feedback, temporary exploration, return, connection recovery, Stop, switching between plugins, two panes and the phone switch. Boris stayed on the last permitted page when Anna opened user administration. A denied occurrence produced no fallback pointer. The browser simulated loss of B during a comparison. The server tests separately exercised per-revision grants. Real demo membership stayed unchanged.
- In 20 cycles of mounting and removing a second region, the active counts returned to zero workers and four resize observers every time. A delayed read did not replace the current drawing. An editable control kept its keystroke. Hiding and revealing a region left its sibling's camera in place.
- The graph writer added separate service graphs for [Diagrams A](../../packages/maxitor-plugin-diagram-a/graph.json) and [Diagrams B](../../packages/maxitor-plugin-diagram-b/graph.json). All eight earlier graphs stayed unchanged. Running each installed export in its own backend container returned the same document as its saved graph, with 83 nodes, 87 edges, five roles and five actions.

## Corrections and remaining gates

Resolving the milestone label used to replace the left pane's workspace while the drawing kept its reader. Depending only on the actual moments restored the left pane's anchors. The ERD now maps each relationship by its source field. The two instances use independent SVG clip paths.

A real two-finger gesture exposed an early stop when pointer capture transferred from SVG to the canvas. The original build stopped at 208.3%. On both rebuilt pages the gesture changed the scale from 250% to 137.5% as the distance changed from 240 to 132 CSS pixels. Fit returned it to 250%. A browser teardown race in the restricted history check was fixed by waiting for the intercepted requests before closing Chromium.

The focused suites passed 19 renderer checks, 36 shared panel checks and 104 Python checks across access, issuance, packaging, catalog behavior, service discovery and the check runner. TypeScript checks passed for the renderer, the client, the core frontend and the new browser checks.

The existing Vite client built successfully and still reported large chunks. The independent library switch belongs to phase 4. Cross-engine comparison and matched performance measurements belong to phase 5.

## Native diagram controls

The two marketplace installations now use the same 28 navigation targets in the Applications and Domains branches. [Try the individual domain controls](quickstart.md#3-install-the-examples-by-hand) in either plugin. The separate family switch and the truncated map filter are gone. Both plugins expose the original toolbar for each view, the complete list of node types and the Actions and Roles icons.

| Installed package | Version | SHA-256 |
| --- | --- | --- |
| Diagrams A | 1.0.5 | `80edc7e2e66f327c6142e33b5e0d71674d983e5486e9a03236e4ff1754bf121a` |
| Diagrams B | 1.0.5 | `38e85cb19e728432f8602a3f2f1a7434507ec34e5d7d55debb7033c85b55d814` |
| Drawing library | 1.0.7 | `7414cc7039bfd36aaba7498a479b08c3ab4a01ee01309b8170f7c8ee84ded3a0` |

The clean marketplace exercises installed A alone, B alone and both together. Chromium checked the controls on 28 routes and 14 additional toolbar states in each package. The ten member journeys returned 214 successful responses with 40 distinct [response digests](plugin-reads.json) and made no requests to the standalone viewer. The checks covered hover cards, event field expansion, links back to actions, pinch, fit, retry and restricted reads. Follow, reconnect, Stop, split view, the phone layout and loss of access passed in both packages. Worker and observer counts returned to baseline after 20 cycles.

The original use case diagram only folded all domains at once. In the shared drawing, opening OrganizationDomain now leaves six other domains folded. Clicking the heading folds it again. Enter and Space work on focused domains. A drag moves the canvas. The standalone viewer also restores the individual choices on reload.

The Chromium viewer comparison against the initial capture recorded 65 changed records and 46 changed screenshots across 152 cases. The records cover 43 change filters with persistent status signs, 17 use case SVG snapshots with interactive headings, three map read traces and two records for the restored phone events view. A paired replay with the saved original build matched the phone events view, map data and requests. Map screenshots during animated zoom still differ. Exact screenshot parity remains open. The long domain tooltip overflows in both builds.
