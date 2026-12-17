# Organization Event Log and the Now scale

[Specification](../spec.md#user-scenarios--testing) · [Grant and credential boundaries](authority.md) · [History reference](../../../docs/plugins/history.md) · [Worked example](../events-guide.md#what-you-can-see-and-undo)

## Scope and grant

One organization can grant its Event Log installation access to the shared journal. The source set is the core plus **every plugin enabled for that organization**, including writers added later. Cover all typed organization events across event names, channels and levels. The first two Notes events are useful examples. Neither an ordinary wildcard subscription nor the platform operator's diagnostics gives journal access.

1. The reviewed `io.github.bystrovmaxim.event-log` package declares one `events.journal` receiver and the delivery extension requirement. It needs no Notes dependency. Reserve journal mode for that identity. Reject ordinary subscription keys inside this mode and any attempt to request the grant via `from: any`, graph edges, service credentials or a plugin-supplied role.
2. The core's installation plan shows the requesting release, the digest, the organization, current writers, future writers and all channels including debug and security. Require an explicit, initially unselected administrator approval for the journal. Validate the same principal and writable tab on confirmation. Deny forged approval, wrong organization and stale release. Store approval for the exact installation and reviewed release. Cancellation leaves the existing selection unchanged.
3. A release change requires renewed approval of the replacement digest. Keep an uninterrupted authorized period only on a compatible handover with approval and verified pending data. An ordinary enablement after a gap starts a fresh period. Revocation ends delivery and access to rows, bars, details and cached views. Require a new grant to reopen. Previously saved results follow the plugin's existing storage lifecycle. Do not backfill the gap.
4. Enforce eligibility in the core, at dispatch and at the journal read boundary. For journal reads and deliveries, the core verifies the current grant and active release under the lifecycle guard. Bind the resulting authorization to this organization and installation. Refuse an obsolete grant even if a prior short-lived token has not expired. Revalidate protected reads through a scoped core decision. Clear protected state on authorization loss or organization change.

## Revoking access in open tabs

1. End the grant under the lifecycle guard. From commit, refuse new reads and deliveries under the withdrawn grant, including direct history calls and requests using an unexpired proof. Retain saved entries.
2. After commit, call [`PresenceRegistryController.invalidate`](../../../packages/maxitor/maxitor-core/maxitor/core/presence/registry.py) for the affected organization, as [disabling a plugin](../../../packages/maxitor/maxitor-core/maxitor/core/plugins/actions/disable_plugin_action.py) already does. A failed withdrawal sends no notification. The existing permissions change signal (`4411`) prompts each connected tab to recheck access, including Follow.
3. During the [frame's access check](../../../packages/maxitor/maxitor-core/web/components/frame/Frame.tsx), unmount the protected panel and its history view. Discard rows, titles, counts, selection, cached bars and row details. Ignore completions from the old view even after rapid reapproval. Use the normal frame lifecycle without a full tab reload or changes to the scale, its cache or the history protocol.
4. Recheck the [readable page](../../../packages/maxitor/maxitor-core/maxitor/core/presence/page_access.py) against the current tree and grant on reconnect. Keep the journal hidden pending authorization. When denied, return to an allowed page. Back, saved links and Follow must pass the same checks. A new grant requires fresh reads before showing saved data.

## Capture all writers without widening ordinary delivery

Build a catalog from the loaded typed domain events of each core and plugin release. Include name, field types and organization binding for the journal. A type's presence in this catalog does **not** offer it for ordinary delivery. Use the existing `sends` contract exclusively for ordinary recipients. The organization grant adds one protected route for plugin fields and core metadata. A plugin can emit a journal fact without declaring a public subscription contract.

- Use the SDK machine factory in each managed writer, including plugins that send no public events. Enable the capture path when the selected extension supports the journal. Derive the writer and version from verified process identity. Resolve the organization from trusted action context or the catalog's declared organization field for an off-address core fact. A shared service account, sign-in outside an organization or unlabeled text line cannot select an organization.
- Record each eligible typed business, security, debug or compliance fact once with one source id. Validate supplied plugin fields against the type in the installed catalog, including combinations without public offers. Only offered combinations may reach ordinary subscribers. Never downgrade an invalid offered event to metadata.
- At acceptance resolve grant, writer and subscriber from the authoritative registry. Check that writing time is at or after the start of the current grant and both applicable enablement periods. Close old grant periods even after missed transitions. Allocate one position in the existing per-organization Event Log queue in the same transaction as ordinary fan-out and acceptance. If no grant exists, allocate no journal copy. A repeat or extra ordinary match can never produce another row.
- Use `JournalEvent` for the original id, authenticated source, source event name, writing time, channel, level, queue position, acknowledged mark and optional `fields`. Copy every validated plugin field unaltered after publication checks. Keep plugin keys nested so collisions cannot change delivery metadata. Core events, including `InvitationAcceptedEvent`, carry metadata alone. Render values as text. Keep the grant and source checks independent of ordinary subscriptions. A plugin determines its own event shape.
- Use the same queue, retry, idempotence and retention rules as [ordinary deliveries](delivery.md). The journal receiver commits its receipt and one versioned `event_log_entries` record together. Never journal the journal transport's own intake, health, acknowledgement, render or retry diagnostics. Keep those signals operational. An independently emitted organization fact such as a manual skip is a new event and must be recorded once. Exercise the idle system after a delivery to prove no self-sustaining loop.
- Resolve coverage at startup, plugin activation and version changes. A legacy writer that lacks the capture path cannot be reconstructed from old logs. Preserve its existing operation, flag the affected source and gap in Plugins and Event Log, and require a compatible writer build to restore complete coverage. Test every enabled writer on the target release, including a storage-free writer and a writer with no ordinary sends. A run with an uncovered source cannot pass the all-writer acceptance check.

## One native history

Use the standard [gateway source](../../../packages/maxitor/maxitor-core/web/components/scale/source.ts) and SDK history format 2. The [Event Log page](../../../packages/maxitor-plugin-event-log/web/app/%5Borg%5D/history.ts) declares only activity bars in `PanelPage.history`. Event Log has no milestones or milestone cards. The core scale, gateway and panel library stay unchanged.

```json
{ "bars": "event_log_bars" }
```

The plugin serves two authenticated reads under `/p/event_log/api/{organization}`. Both require a current administrator and journal grant. Deny reads with the delivery role.

| Request | Result |
| --- | --- |
| `GET /entries` | Return rows newest first, with an optional `at` and a cursor bound to the organization, grant and moment. The row supplies the source, event name, both times, channel, level, id and all available plugin `fields`. |
| `GET /history/event_log_bars` | Count every version opening in `(from_at, to_at]` using SDK `bars_of`. Width is 1 to 2,592,000 seconds. A saved entry contributes one addition even if the source event was a rename. Omit empty bars. List pagination never limits the counts. |

Use `event_log_entries_versions.valid_from_at` as `saved_at` for the list and bars. The [standard history index](../data-model.md#plugin-results) supports these intervals. Keep the writer time for display. A delayed event cannot change an earlier view. At Now refresh rows and bars on the same watermark within five seconds of persistence. Use `useMoment()` for time selection, links, Back, reload and returning to Now. Open details from the row. Viewing the past makes no writes, acknowledgements, replays or skips.

## Acceptance

With both plugins enabled before approval in story 5, compare four saved ids with the rows and a sum of four additions at multiple zoom widths. Verify that there are no milestone markers or card requests. Open each row's details. Select the second save time, reload the two-row view, then return to four rows at Now. Verify close timestamps, an event on the interval boundary, a delayed arrival, a retry, withheld approval, revocation during a pending delivery and stale links. In a separate run, connect a writer after approval and verify the core installation or enablement event and subsequent plugin events exactly once by id. Ordinary subscribers still see only declared direct sources. A user in another organization and a non-administrator learn no names, titles, details or counts.
