# Tasks for #76 — Presence and following

[Issue #76](https://github.com/bystrovmaxim/gnomon/issues/76) · [Specification](spec.md) · [Plan](plan.md) · [Research](research.md) · [Data model](data-model.md) · [Stand walkthrough](quickstart.md)

The nine headings are the issue's commit boundaries. US1–US7 are the numbered scenarios in the specification. Tasks below describe remaining work, including checks on the existing prototype. A checked requirement in the planning checklist is not an implementation result.

Paths start at the repository root unless prefixed with one of these directory names:

| Prefix | Directory |
| --- | --- |
| CORE | `packages/maxitor/maxitor-core/maxitor/core` |
| WEB | `packages/maxitor/maxitor-core/web` |
| PANEL | `packages/maxitor-panel/src` |
| SDK | `packages/maxitor-plugin-sdk/src/maxitor_plugin_sdk` |
| NOTES | `packages/maxitor-plugin-template` |
| SPEC | `specs/088-presence-following` |

New file paths below identify proposed locations. [P] marks work that can run alongside its named partner after their common prerequisite. For every phase run only its targeted checks, demonstrate that breaking the new behavior fails the intended test alone, then restore the behavior. One phase is one commit when explicitly authorized; update the issue checkbox after that commit. Run the Spec Kit consistency analysis before implementation and resolve critical findings.

**Completion rule for every applicable phase.** In each phase that changes a package contract, raise the package version, align its manifests and add its dated package changelog entry in the same change. In each phase that changes the model, resources, actions, roles or AOA pin, regenerate the affected service graphs as the last step after the phase tests pass and include changed graph files in that phase's commit. Each package entry uses the new version and the constitution’s date/time heading. Rule 67 names the root entry point `./update-graphs.sh`. It is absent in this checkout. In the first graph-changing phase (phase 2), supply that entry point as a thin wrapper around the repository's documented `graph-builder write --config graph-builder.toml`; propagate its exit status. Subsequent graph-changing phases use the same entry point.

## Phase 1 — Reconcile and review the mockup

- [x] T001 Update the shared fixtures in `specs/072-maxitor-core/mockup/presence.js` and `presence.css` beside it. Show a follower switching to an independent tab on the same page without sharing its pointer, independent people on the same page, indirect groups, a split, last-used tab and capacity refusal. Make the 15-second grace period distinct from the ten-second stale pointer deadline.
- [x] T002 Exercise Save and follow, failed save, discard and cancel in the administration and canvas mockups at `specs/072-maxitor-core/mockup/index.html` and `specs/079-time-scale/mockup/index.html`. Demonstrate a read-only follower, an independent editor and preservation of a former leader's private draft on hand-over.
- [x] T003 Walk both prototypes on desktop and phone with the maintainer. Record coverage, corrections and the actual acceptance decision in `specs/072-maxitor-core/mockup/presence.md`. Production phases start after acceptance.

## Phase 2 — Presence and the active tab (US1, US6)

Implemented and verified in the working tree. The [stand record](quickstart.md#phase-2-verification-12-december-2026) covers the public upgrade, selection and capacity recovery.

- [x] T004 [P] [US1] Add core tests in `packages/maxitor/maxitor-core/tests/test_presence.py` for absent/expired sessions, origin, organization membership, process admission, exact grace expiry and stale close callbacks. Assert independent users receive no peer motion.
- [x] T005 [P] [US6] Add shell tests in `WEB/tests/presence-tabs.test.ts` for duplicate tabs, focus switches and reconnect. One person appears once; passive navigation must not steal active status.
- [x] T006 [US1] Implement transient bindings, connection generations, admission slots, per-page indices and the injected clock in `CORE/presence/registry.py`; add named core actions under `CORE/presence/actions/`. Provide the rule-67 entry point for this first graph-changing phase as described above. Issue bindings independently of socket slots. Reject mismatched bindings; release each slot once.
- [x] T007 [US1] Declare the authenticated socket and binding action in `CORE/server.py` with settings in `CORE/settings.py`. Implement the versioned attach/snapshot/delta contract, including ordered chunks and current account/membership checks. Verify the public-origin upgrade through `WEB/next.config.ts` on the stand and the core-only install in `packages/maxitor/pyproject.toml`. HTTP success alone does not prove the upgrade.
- [x] T008 [US6] In `WEB/components/frame/Frame.tsx` and `WEB/components/frame/TopRow.tsx` keep one connection per tab across page changes. Render the page roster and follower counts from the selected tab per person. At saturation, preserve the page and ordinary actions, show the header notice, retry and clear it when admitted.
- [x] T009 [US1] Walk two accounts, two tabs of one account and a second organization using `SPEC/quickstart.md`. Fill the test slot limit, open an extra tab, free a slot and observe automatic recovery without disconnecting the first sessions.

**MVP:** signed-in people can find one another in the existing header, including on a phone. Phase 3 adds the first end-to-end Follow action.

## Phase 3 — Follow, navigation and read-only editing (US2, US3, US6, US7)

- [x] T010 [P] [US2] In `packages/maxitor/maxitor-core/tests/test_follow.py` cover chains, self-follow and cycle refusals, duplicate and stale requests, Stop splitting a group, and loss/return of the leader at either side of 15 seconds. Check resulting edges, tab modes and group revisions.
- [x] T011 [P] [US7] Add direct mutation acceptance tests in `packages/maxitor-plugin-sdk/tests/test_follow_guard.py` for missing, stale or mismatched bindings, delegated user calls and independent tabs per [access contract](contracts/access.md). Assert refusal occurs before a data change.
- [x] T012 [US2] Implement serialized Follow and Stop in `CORE/presence/actions/` using the indices in `CORE/presence/registry.py`. Track one outgoing edge per person with its owner tab. Invalidate obsolete deliveries on a split. Apply and acknowledge the write restriction in the same transition.
- [x] T013 [US6] In `WEB/components/frame/PageFrame.tsx` and `WEB/components/frame/SidePanels.tsx` apply the leader's authorized panel address across tabs, plugins and A/B. Carry path, filters, view, mode and moment; ignore incoming navigation as a source of local activity. Confirm outsiders retain their own location.
- [x] T014 [US7] Propagate the server-bound tab and revision through `WEB/proxy.ts`, `CORE/plugins/actions/pass_request_action.py`, `CORE/plugins/plugin_tokens.py` and `CORE/plugins/actions/exchange_token_action.py`. Keep session, audience, scope and role checks. Preserve the binding on dependency calls.
- [x] T015 [US7] Implement the current-mode SDK guard in `SDK/follow_guard.py` and apply it to all Notes data-changing actions registered in `NOTES/src/maxitor_notes/app.py`. Enforce the same ordered decision in core administration, including server action calls through `WEB/lib/core.ts`. Inventory all writes; preserve independently authorized access during socket saturation.
- [x] T016 [US7] Wire the page editor handshake in `PANEL/PanelProvider.tsx`, Notes `NOTES/web/app/[org]/items/[item_id]/DraftView.tsx` and `WEB/components/administration/AdminDialog.tsx`. Wait for save success or explicit discard; cancel and failed save retain the draft. Check compatible panel and backend contracts before enabling following on a writable plugin.
- [x] T017 [US3] Establish recipient-specific page/record authorization and invalidation at `CORE/presence/actions/` and `NOTES/src/maxitor_notes/organization_auth_coordinator.py`. Keep the last still-authorized page on denied navigation, clear revoked content and auto-resume on the next authorized leader view, including history and A/B. Test followers with different rights in the same group. Expose this decision to phases 5 and 7. Exercise role revocation, a direct Users mutation and a direct Notes edit in `SPEC/quickstart.md`; verify database state and absence of mail or other side effects.

## Phase 4 — Follow the page while moving the camera (US2, US3)

- [x] T018 [P] [US2] Add camera observation and application to `PANEL/canvas/MaxitorCanvas.tsx`; report user-initiated movement and suppress feedback on applied remote movement. Keep the latest leader frame while detached.
- [x] T019 [P] [US3] Add regression fixtures in `WEB/tests/administration.test.ts` for an open editor, selection, scroll and popup Escape during presence-only updates. Include comparison-pane identity and the phone layout.
- [x] T020 [US2] Connect the camera and one workspace return target through `WEB/components/frame/SidePanels.tsx` and `WEB/components/administration/AdminCanvas.tsx` per [panel contract](contracts/panel.md). Pan away, change leader filters, then return in A/B. Check that opening People or scrolling filters does not detach or refit.

## Phase 5 — Anchored cards and tooltips (US5, US3)

- [x] T021 [P] [US5] Add panel card/tooltip contract tests beside `PANEL/protocol.ts` for the four personal/leader switch combinations, A/B side and an unreadable anchor.
- [x] T022 [P] [US3] In `packages/maxitor/maxitor-core/tests/test_shared_anchors.py` verify that a historical read or an untrusted client anchor cannot authorize delivery. Revoke access and inspect both the wire and rendered overlay.
- [x] T023 [US5] Implement leader anchor publication and recipient filtering under `CORE/presence/actions/`. Bind to page, side, group and access revision; invalidate stale queued overlays. Send anchor identities only to authorized recipients; resolve content as the viewer.
- [x] T024 [US5] Wire local openers into `PANEL/PanelProvider.tsx`, `PANEL/content/Card.tsx` and `PANEL/compare/DiffCard.tsx`. Use the existing bottom-toolbar switch, preserve private plugin cards and suppress unavailable local anchors. Walk all four combinations on desktop and phone.

## Phase 6 — Hand over leadership (US4)

- [x] T025 [P] [US4] In `packages/maxitor/maxitor-core/tests/test_take_lead.py` cover competing requests, duplicate commands, membership through a chain, outsider refusal and the three-second boundary.
- [x] T026 [US4] Implement the atomic hand-over in `CORE/presence/actions/take_lead_action.py`. Reparent every member directly to the new leader, update tab write restrictions, notify the former leader and publish one authoritative revision.
- [x] T027 [P] [US4] Implement the revision-driven notice, phone action and cooldown in `WEB/components/frame/TopRow.tsx` against the agreed transport contract. Preserve the former leader's private draft through a forced transition. Integrate with T026 and prove the draft survives navigation without submitting it.

## Phase 7 — Private pointers and measured capacity (US2, US3)

- [x] T028 [P] [US3] Write delivery tests in `packages/maxitor/maxitor-core/tests/test_presence_relay.py` with the seven-person split from the spec. Exercise the same-person two-tab wire test in `SPEC/spec.md` in both directions, including queued samples after a binding change. Test stale buffered samples, access revocation, two organizations, an independent observer and malformed or oversized frames.
- [x] T029 [P] [US2] Implement within-anchor coordinates, pane identity, sampling at most 20 times/s and expiry of stale samples at ten seconds in `PANEL/canvas/anchors.ts` and `PANEL/canvas/GroupPointers.ts`. Verify that a movement within one anchor is visible across different zoom levels.
- [x] T030 [US3] Implement the validated relay and bounded drain in `CORE/presence/registry.py` per [presence contract](contracts/presence.md). Require participating sender and recipient bindings even when both tabs of a follower have the same page and permissions. Preserve ordered control traffic, coalesce positions fairly and recheck current eligibility at delivery. Retain the 80 incoming frames/s and 4,096-byte bounds. Never truncate group membership to shed load.
- [x] T031 [US2] Build a load driver and browser paint probe alongside `WEB/scripts/check-core.mjs`. Document actual invocations and results in `SPEC/quickstart.md` and `SPEC/verification.md`. Run 100 movers of 100 and 10 movers of 1,000. For each workload, warm up for 30 seconds, then measure for 2 minutes. Exclude warm-up samples. Pass when p95 movement-to-display latency is at most 200 ms, p95 observer frame interval is at most 33 ms, there are zero unexpected disconnects, and the pending delivery queue shows no sustained growth at constant offered load. Record movement-to-display latency, frame times, disconnects, queue growth, CPU, memory and bytes. When establishing the per-process capacity, confirm the candidate sustainable connection count with a separate 10-minute hold at constant load. Report queue depth over time and disconnects; a growing backlog or unexpected disconnect invalidates the candidate. Record hardware, duration and workload.
- [x] T032 [US3] Execute the end-to-end checks in `SPEC/quickstart.md` on the pushed implementation: private groups on one page, zero outsider traffic, split, revocation, mobile and A/B on Notes and administration. Exercise ordinary pan, zoom and entity selection on the standalone ERD. Record these #76 results independently of #77.

## Phase 8 — Retire rooms and update the plugin concept

- [x] T033 Inventory consumers of the legacy room entry and `packages/maxitor/maxitor-web/maxitor/web/api/app.py` route. Retire obsolete entry points only on surfaces already migrated in #76. Preserve supported standalone viewer callers. The installed viewer’s single collaboration connection and two-session ERD acceptance belong to #77 phase 5.
- [x] T034 Rewrite the room entry, vocabulary and sharing examples in `docs/plugins/concept.md` around organization presence and implicit groups. Verify examples against the implemented contracts, including what an independent participant sees.

- [x] T034a [US2, US3, US7] Implement and verify the shared panel window contract against an installed earlier plugin and a separately constructed, unregistered popup. Check layout, scrolling, stacking, closure, value redaction, denied delivery, passive controls and old peers.

- [x] T034b [US2, US7] Require zero differing pixels with focus in an empty and filled editor. Check the installed panel in two sessions, keep focus and scroll in place, and verify that changing a single pixel fails the test. Compare a controlled single-line editor after local re-render and horizontal scrolling as well.

- [x] T034c [US2] Keep a participating pointer visible across the Users table, controls and dialogs, including a stationary pause. Test page and anchor grants, leave, reset and stale sample expiry.

- [x] T034d [US2, US3] Preserve the exact CSS camera origin through a follower drag and return. After a comparison filter changes, restore both panes even when an installed panel suppressed a camera echo. Verify each side independently in Users and Notes.

- [x] T034e [US2, US3] Add authorized selection, live branches, legends and primary click rings to the common frame. Check both comparison halves, ordinary installed panels, stale and private state, reduced motion and local state after Stop.
- [x] T034f [US3] Explain blocked personal navigation in desktop and phone frames. Keep the current page, offer Keep following and Stop following, and preserve normal navigation after Stop.

- [x] T034g [US2, US3] Preserve the participating tab through a full reload. Test both roles, simultaneous reload, read-only mode, independent tabs, Stop, session replacement, expiry, cameras and navigation.

- [x] T034h [US2] Align the shared Return action with the panel's zoom and card controls. Check hit areas, painted zoom symbols and page actions on desktop, phone and side-by-side views, including installed Notes.
- [x] T034i [US2] Move Follow, Take lead and panel announcements to one core stack. Test persistence, legacy duplicates, namesakes, dismissal, safe panel messages, trusted sender, mobile layout and isolation between viewers.
- [x] T034j [US2] Separate the passive leader label from Stop and Take lead. Check the live header and compact menu at narrow widths, silent exit and the first camera report after reload in each pane.

## Phase 9 — Verify, document and release

[Local verification and release inventory](verification.md#phase-9--local-verification-14-december-2026) cover all nine phases. See [published verification](verification.md#published-verification) for the browser results, CI corrections and live check links.

- [x] T035 Audit the branch against the phase completion rule: inspect each applicable commit for its graph and dated package entry, then verify all affected versioned levels (including `version.toml`), manifests and lockfiles agree.
- [x] T036 Record the closing check-run evidence in `SPEC/verification.md` using the repository's `.github/workflows/ci.yml` and `scripts/run_checks_with_log.sh` workflow. Fix findings to zero; CI owns the full suite. Record browser checks separately on the matching pushed commit.
- [x] T037 Document the feature in `docs/plugins/tutorial/12-presence-and-following.md`, `docs/plugins/tutorial/13-tests.md`, the tutorial index, `packages/maxitor/maxitor-core/README.md` and the affected SDK/panel pages. Include a runnable example of following across Notes and Users, a refused edit and a successful independent-tab edit.
- [x] T037a Review [Core API reference](../../docs/plugins/core-api.md) against the shipping panel, SDK, gateway and core contracts. Run the coverage and example checks, document any additions or compatibility limits and link the reference from the tutorial.
- [x] T037b Review [Core and plugin responsibilities](../../docs/plugins/responsibilities.md) for both sides’ obligations and exclusions, including access, writes, history, shared UI, camera, notifications and private data. Repeat these two reviews in later steps whenever the boundary changes.
- [x] T038 Write the closing article in `docs/CHANGELOG.md`. Describe shipped behavior and measured capacity on the named stand. Check the branch contains the docs, graphs, versions, tests and changelogs before opening the complete PR on explicit instruction.

## Execution order and independent checks

The commit sequence is 1 → 2 → 3 → 4 → 5 → 6 → 7 → 8 → 9. Within phase 3 keep Follow unavailable on writable surfaces until the authoritative write check is working. Within phase 7 bring the client and relay together before running the load driver. Parallel pairs after their phase prerequisites: T004/T005, T010/T011, T018/T019, T021/T022, T025/T027 (UI against the contract), and T028/T029. Shared-file integration follows each pair.

| Story | Independent acceptance case |
| --- | --- |
| US1 · P1 · Find a colleague | Two accounts see one another on Users; another organization sees neither. At process capacity the extra tab retains ordinary page actions. |
| US2 · P1 · Explore together | Follow across Users and Notes, pan away, return and stop. A third independent account keeps its view and receives no motion. |
| US3 · P1 · Preserve page and access | Keep an edit and scroll position through a header update; revoke rights in history and inspect the event stream as well as the screen. |
| US4 · P2 · Change leaders | In a three-person chain a cycle leaves links unchanged; a hand-over flattens the group and starts one cooldown. |
| US5 · P2 · Explain a detail | All four card switch combinations work at a shared readable anchor; a protected anchor is never delivered. |
| US6 · P1 · Follow a person across tabs | Move the leader's focus between two tabs. The follower moves once and the previous page loses the leader's circle. |
| US7 · P1 · Edit independently, follow read-only | Resolve the private draft before Follow. Direct writes from the following tab are refused and the same person's independent tab can save. |
