# Implementation plan — presence and following

**Branch** `feature/issue-76-presence-following` · **Date** 2026-12-12 · [Issue #76](https://github.com/bystrovmaxim/gnomon/issues/76) · [Specification](spec.md)

## Summary

The core owns who is present, which people follow one another, and which tab is allowed to change page data. The shell shows everyone on the current page. Pointer traffic stays within the private group formed by follow links. A plugin continues to own its page, access rules and card contents. The maintainer accepted the desktop and phone demo on 12 December 2026 and authorized core implementation.

## Technical context and source layout

| Boundary | Implementation target |
| --- | --- |
| Core service | Python 3.12+, pinned AOA Action Machine/FastAPI adapter and Uvicorn, under `packages/maxitor/maxitor-core/maxitor/core/`. Declare the presence route and messages in the core server. Construct and inject the collaboration registry at application startup; keep rules in actions and transport/connection mechanics at their boundaries. |
| Identity and storage | PostgreSQL 16 remains authoritative for existing accounts, roles and plugin access. Keep live links, timers, connections and positions transient. See [data model](data-model.md). Run one registry authority with the core HTTP and socket paths in this design. |
| Core web | React 19, Next 16 and TypeScript in `packages/maxitor/maxitor-core/web/`. The site entry point carries same-origin upgrades. The organization shell maintains the tab connection across navigation; the existing header renders participants. Keep pane lifecycle and collaboration lifecycle separate. |
| Shared page library | Extend `packages/maxitor-panel/src/` and the existing administration and plugin frame bridges. Use the existing panel address, side and stable anchors. See [panel contract](contracts/panel.md). |
| Mutation authority | Extend the core gateway, core organization actions and `packages/maxitor-plugin-sdk/`. Bind user-originated mutations to the server's current tab state. Notes in `packages/maxitor-plugin-template/` is the reference plugin. See [access contract](contracts/access.md). |
| Legacy viewer | Use `packages/maxitor/maxitor-web/` for the retained camera, pointer and following semantics. Retire the legacy room UI and routes as their consumers migrate; coordinate the viewer plugin dependency (#77). Do not leave two competing collaboration sessions attached to a page. |
| Validation | Python action/adapter tests, typed panel and shell checks and real browser sessions on desktop and phone. Measure both agreed workloads, browser rendering and per-process saturation on a recorded stand. See [validation guide](quickstart.md). |

## Issue phases and acceptance evidence

The nine issue phases map to [tasks.md](tasks.md). In each phase that changes a package contract, raise the package version, align its manifests and add its dated package changelog entry in the same change. In each phase that changes the model, resources, actions, roles or AOA pin, regenerate the affected service graphs as the last step after the phase tests pass and include changed graph files in that phase's commit. Rule 67 names the root entry point `./update-graphs.sh`. It is absent in this checkout. In the first graph-changing phase (phase 2), supply that entry point as a thin wrapper around the repository's documented `graph-builder write --config graph-builder.toml`; propagate its exit status. Subsequent graph-changing phases use the same entry point.

| Phase | Deliverable and evidence |
| --- | --- |
| 1. Mockup | Reconcile the existing [walkthrough](../072-maxitor-core/mockup/presence.md) with the clarified behavior, especially follower write refusal, private groups and the overload notice. Review both surfaces, phone and desktop, with the maintainer. The maintainer accepted the desktop and phone demo on 12 December 2026 and authorized core implementation. |
| 2. Presence | Register an authenticated tab independently of socket admission. Authorize the connection for its organization and current page, select the last-used tab per person and report changes to the existing header. Prove no cross-organization presence, one circle per person, grace expiry and saturation/retry without disrupting ordinary actions. |
| 3. Following | Apply address changes through the existing shell. Serialize link, cycle and split decisions. Wire the server-side write guard and dirty-form entry into core and plugins in this phase. Exercise real Notes and Users edits in a following and an independent tab. |
| 4. Frame | Observe actual camera moves on the common canvas. Keep the follower's loose frame local and restore it with one target. Verify existing selection, modal Escape, scroll and A/B behavior. |
| 5. Cards | Share only authorized semantic card/tooltip anchors from the group leader; resolve contents locally. Exercise all four switch combinations and revocation in a historical view. |
| 6. Hand-over | Atomically replace the group links, update write modes, notify the former leader and enforce the three-second cooldown at the authority. Test competing requests and the former leader's unsaved draft (retain locally; never auto-submit it). |
| 7. Pointers | Relay only between participating tab bindings of authorized group peers (the follower-link owner or the root’s selected tab), invalidate queued updates after a split and keep a stationary pointer visible by renewing its position while the source remains in the pane. Expire stale samples after ten seconds. Verify no outsider receives an event. Run the two load profiles with the timing and thresholds in the specification. Confirm per-process capacity in a separate 10-minute hold when determining the stand limit. |
| 8. Concept | Replace the room entry, invitation link and name-dialog description in `docs/plugins/concept.md` with organization presence and implicit groups. Retain legacy viewer support until its migration in #77. The #76 release gate uses real Notes and administration plus standalone ERD gesture and selection checks; #77 owns the two-session test inside the installed graphs plugin. |
| 9. Delivery | Update the tutorial index, chapters 12 and 13, core README and affected package docs. Audit phase commits for aligned versions, package changelogs and generated graphs. Write the repository-wide closing article last. Follow the repository's closing-check, documentation, changelog sequence. |

## Constitution check

| Gate | Before research | After design |
| --- | --- | --- |
| Spec first; accepted vs proposed; measurement | FR-001–011 and phase-1 review govern scope. | [Research](research.md) identifies existing code separately from design choices. The workload numbers are test inputs. Results and prototype acceptance are still pending. |
| Data and resources (24–27, 65–66) | No new persistent business entity required. | Registry lifetime is explicit and injected, no action globals; typed connections/wrappers and registered actions own current state and transitions. Preserve existing database ownership. |
| Actions, adapters and context (41–49, 63–66) | Keep decisions in named actions and declared context. | [Presence contract](contracts/presence.md) separates control from transient relay. Route-local connections, settings and clock dependencies must be substitutable; the deployment gate exercises the actual adapter and public upgrade. |
| Authentication (55–58) | Session and plugin token rules remain binding. | Current access applies even in historical views. Preserve scoped short-lived signed plugin tokens, check live write mode at the action boundary, and withhold unauthorized anchors. Session credentials never enter the page protocol or logs. |
| Graph and release (60, 67–71) | Service graph and versions accompany implementation. | Rebuild affected entries from `graph-builder.toml`: Maxitor includes core and viewer; Notes has its own graph. Apply version-gate to all touched versioned levels including the root. Run phase-specific adversarial tests; CI owns closing checks and browser checks run locally on pushed commits. |

No constitutional exception is proposed. The design artifacts are ready for task decomposition. Run consistency analysis before implementation; phase-1 acceptance was recorded on 12 December 2026.

## Application window fidelity

Keep capture and inert rendering in the shared panel package, using the same trusted document bridge for existing and future builds. Reuse the active tab, pane, authorization, reset and chunking path. Separate control provenance from measured appearance. Verify exact geometry on different viewports, scroll, stacked windows, unregistered controls, privacy before transmission, read-only behavior and compatibility with earlier relays. No new persistent state or plugin migration.

Verify the browser paint path while typing with a strict pixel comparison. Keep the author’s input focused and editable and the follower's controls inert. Reproduce the error on an installed older panel before correcting the shared frame. A one-channel change in a single pixel must fail the comparison. Keep the preview in place when the authorized local dialog renders again. Negotiate the active field's scroll offsets before sending them. Supply approved text to controlled native fields as read-only render inputs. Validate the full Plugins dialog during partial input, validation, redraw and clear.

## Camera return and comparison filters

Use the ERD top-left origin and absolute zoom for each pane. Carry the CSS translation alongside the centre for readers that can use it directly. Keep the existing centre and viewport fallback. Treat a trusted panel report for the new path, query, moment and side as evidence the view is mounted. Older canvases suppress a camera echo when the last frame came from a leader. Their scoped card report also confirms the mounted view. Exercise this path after a real filter change in Users and in the installed Notes comparison.

## Shared attention and navigation feedback

Extend the existing authenticated shell and pointer messages. Check a selection under both participants' page, moment, side and record grants. A pane sees the matching local anchor and public legend without synthetic events. Keep tree expansion separate from local choices, with opaque references resolvable against the recipient's own tree. Use the ERD two-ring click timing with a reduced-motion display, independent of cursor coalescing. Guard local section changes before the frame leaves its route. Preserve leader-driven navigation, access pause, camera return and explicit Stop.

## Reload recovery

Treat F5 as a new document in the same participating tab. Hand off its existing server binding at page exit and consume it once on a confirmed reload within the 15-second reconnect window. Reuse the normal socket attachment and the first authorized view. Test continued camera motion and navigation alongside the header, including a fresh tab that inherits its opener's browser storage. Wait for both comparison panels to install their editor handlers before checking drafts.
