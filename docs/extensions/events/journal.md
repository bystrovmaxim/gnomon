# Read the organization journal

[Organization events](index.md) · [Plugin history](../../plugins/history.md) · [Permissions and recovery](operations.md)

[Event Log 1.3.0](../../../packages/maxitor-plugin-event-log/src/maxitor_event_log/maxitor-plugin.yaml) depends on the events extension. It can start with only core events. Each plugin enabled later joins the source set automatically. If an active writer cannot capture events, the page names the gap. For an ordinary receiver, choose a [required Notes connection](../../../packages/maxitor/maxitor-core/tests/events_host/fixtures/notes_observer/maxitor-plugin.yaml) if it needs Notes to function or an [optional connection](../../../packages/maxitor/maxitor-core/tests/events_host/fixtures/optional_observer/src/optional_observer/maxitor-plugin.yaml) if it can work alone.

## Review incoming access

Open **Settings → Plugins** and choose **Details** or **Install**. Under **Incoming events**, read each source, receiver, event name, channel and level together. Read **Matches** and **Since** to see the combinations the selected source actually offers and when coverage began. An inactive rule gives a reason. The provider's **Event subscribers** shows the same connection from the other side. For example, a writer offering `Login/security/warning` and `Edit/business/info` has no match for `any/security/info`. A new `Login/security/info` offer would start matching automatically. Check the warning even when the current list is empty. The [graph projection](../../../packages/maxitor/core/graph_map/maxitor/graph_map/assemble.py) resolves selected offers on a display copy. A protected journal reference stays separate.

**Event Log** requests a distinct organization permission. Verify the organization, extension version, wheel version and SHA-256 digest. Review the list of enabled writers and coverage gaps. A writer without capture cannot contribute events. Approval covers the core, all enabled plugins, future writers and every level and channel, including debug and security. Only the organization's administrators can open the journal.

The checkbox starts clear. **Cancel** leaves the installation untouched. Select the checkbox and **Approve and install** in the same writable tab. A changed release or review requires reopening the plan. PostgreSQL checks the approval again when enabling the installation. The controlled upgrade also checks pending inputs before a switch.

The writer, journal installation and current approval must all cover the writing time. A new installation or a new grant cannot import earlier events. Approval includes plugin types without public offers.

The [journal action](../../../packages/maxitor-extension-events/src/maxitor_events/actions/project_journal_event_action.py) copies the verified source, event name, channel, level, writing time and delivery identifiers. It places every supplied plugin field under `fields`. The plugin chooses those fields in its event type. A nested `writer` or `id` stays there and cannot override the source or delivery id. Core events such as an accepted invitation expose metadata alone. The grant generation stays in private storage.

A signed administrator proof is checked on every read. A tab following an administrator still needs its own authority. To revoke access, open the installed plugin's details and choose **Withdraw journal access**, then **Confirm withdrawal**. When the transaction commits, the previous approval expires. The existing permission change signal closes the view in connected tabs, including Follow. The page discards cached rows, counts, bars and open details and ignores late replies. The server refuses the earlier proof even after a new grant. Saved results survive withdrawal. Events written in the gap never enter this journal.

## Compare a receiver with the journal

Suppose Notes publishes a rename while an optional observer has no matching rule. An approved Event Log
can save it immediately. Enabling that observer later leaves its counter unchanged until the next
matching write. In the opposite direction, withdrawing journal access leaves an active observer running.
The [recovery exercise](operations.md#changing-the-installation) shows these decisions separately.

**Access revoked** on an ordinary rule closes only positions covered by that permission. Earlier journal
entries remain available to an authorized reader. A new journal approval starts a fresh interval. It cannot
fill in the gap. When disabling a source, use the [pending count](operations.md#before-disabling-a-source)
to find the affected receiver. The journal is never a source of retries for other plugins.

## Four entries in Atlas

Complete the [isolated setup](setup.md#run-an-isolated-example) and keep the same shell. The fixture enables Notes and a synthetic task source before granting access to an empty journal. It prepares an invitation before the grant so only the acceptance appears. Use the following commands once, in order.

```sh
uv run --extra dev python "$HOST" example --root "$RUN_DIR" --organization atlas --accept-invitation
uv run --extra dev python "$HOST" example --root "$RUN_DIR" --organization atlas --add Payments
uv run --extra dev python "$HOST" example --root "$RUN_DIR" --organization atlas --rename-last Billing
uv run --extra dev python "$HOST" example --root "$RUN_DIR" --organization atlas --close-task
```

The driver invokes the real [AddItemAction](../../../packages/maxitor-plugin-template/src/maxitor_notes/actions/add_item_action.py) and [RenameItemAction](../../../packages/maxitor-plugin-template/src/maxitor_notes/actions/rename_item_action.py). The first call supplies the item id and change time used by the second. Each command prints the saved event id and cumulative entry count. Compare the entire list, newest first.

| Count after save | Source | Event | Detail |
| --- | --- | --- | --- |
| 4 | Task source | `TaskClosedEvent` | `task_id` is `task-42` even without a public offer |
| 3 | Notes | `ItemRenamedEvent` | Payments → Billing |
| 2 | Notes | `ItemAddedEvent` | Payments |
| 1 | Core | `InvitationAcceptedEvent` | Metadata without the invitee |

The synthetic task source belongs to the isolated exercise. In an interactive installation open **Settings → Plugins → Marketplace → Event Log**, review **Event sources** and the digest in **Technical details**, then approve the installation. Open **Event Log** in the tree. Each saved event adds one to an activity bar. Select a moment after adding Payments and before renaming it. The acceptance and addition are visible. Reload the historical address to see the same pair. Return to **Now** for subsequent changes. Opening details or choosing a time leaves the source data untouched.

## A new writer joins

```sh
uv run --extra dev python "$HOST" check --root "$RUN_DIR" --group journal
```

In `journal.json` compare `example.expected` and `example.actual`. The three totals are all four, and `bookmark` contains the first two ids. The separate `later` fixture begins with core events. After the grant, the core records `PluginEnabledEvent`, then the new writer closes a task. The list now contains three rows including the earlier invitation. A real install may also issue `PluginInstalledEvent`. Compare the entire source id set, since additional installation actions can add rows. No new dependency or grant is needed for a newly enabled writer.

The `invitations` case sends A twice, then B once. Notes counts 1, 1 and 2 in Atlas. Birch stays at zero. Event Log shows two core entries. A duplicate id, a rejected request or a no-op rename creates no additional entry for that operation.

Event Log displays the action, source and local time. Open a row to see the event name, writer, channel, level, id, UTC timestamps and every supplied field, including nested objects and lists. A new plugin can add a field without changing the extension or the journal.

### Identify an edit in Notes

In Notes, add a note to **Billing** and edit its draft. Open the **Note edited** entry and check that the event type is `NoteEditedEvent`. The [edit action](../../../packages/maxitor-plugin-template/src/maxitor_notes/actions/edit_note_action.py) records the editor from the authenticated account and the item from storage. For example, a **Note edited** row can show **Alex · Billing · #368012af**. Its details include the full identifiers.

```json
{
  "editor_name": "Alex",
  "editor_id": "35aecb79-2aa9-4cc5-a42e-a905682adb28",
  "item_title": "Billing",
  "item_id": "aa4ab336-dcc8-40a0-a59f-8312f7467a6b",
  "note_id": "368012af-77aa-4374-9ffe-fe33b546dc83"
}
```

The stable `note_id` distinguishes two notes in the same item. The name and item title reflect the edit time. If the member had no name, the row shows the account id. Notes leaves out draft text, comments and revision content. An unchanged save emits no event. Earlier entries retain only the data they originally contained.

When designing your own event, include only values that an authorized organization administrator may read later. Omitting `events.sends` prevents ordinary subscriptions. The approved journal still receives the plugin fields. Keep private content out of the type entirely.

## Save a result and expose it on Now

The [receiver](../../../packages/maxitor-plugin-event-log/src/maxitor_event_log/actions/organization_event_action.py) commits one result and its receipt together. The [version opening](../../../packages/maxitor-plugin-event-log/src/maxitor_event_log/storage/event_log_storage.py) supplies the saved time. A delayed rename keeps the original writing time for display and appears only from its saved time. The journal is read-only. Restoring the original item requires a separate action in its owning plugin.

`OrganizationEventAction` saves the event id and position with the verified writer and timestamps. `EventLogStorage.record` writes the nullable `fields` object on `event_log_entries` and opens the corresponding version at the organization's change time. The [registered actions](../../../packages/maxitor-plugin-event-log/src/maxitor_event_log/app.py) are `ListEventEntriesAction` and `EventLogBarsAction`.

| Request under `/p/event_log/api/{organization}` | Result |
| --- | --- |
| `GET /entries?limit=50` | The list in descending queue order, an optional continuation and any missing sources. Pass `at` for a fixed UTC moment. Reuse a cursor only in that organization, grant and moment. |
| `GET /history/event_log_bars` | Counts of additions over `(from_at, to_at]`. Width ranges from one second to 30 days. A rename adds an entry. |

Each read requires a current administrator and a fresh grant check. The [page setup](../../../packages/maxitor-plugin-event-log/web/app/%5Borg%5D/history.ts) passes `{ bars: "event_log_bars" }` to `PanelPage.history`. Now shows activity bars without milestones. All entries in the selected interval count, including those on older pages. For example, four events saved in one minute add four to that minute's bar.

The page reads the selected time with `useMoment()`, sends it to `GET /entries?at=…` and follows `useWatermark` at Now. Opening a row uses the details already returned with it. There is no separate write to Now.

A slow receiver may save at 10:02 a fact written at 10:00. The row shows 10:00, but a history link for 10:01 cannot see it. The plugin supplies ordinary history reads. It does not register a second timeline with the core or create milestones. The [history interface](../../plugins/history.md) also works for pages that do use milestones.

## Measure history

The [17 December run](../../../specs/091-plugin-events/phase-10-history.json) used Event Log 1.3.0 and PostgreSQL 16. Each size started with a separate database. The [fixture](../../../packages/maxitor/maxitor-core/tests/events_host/capacity_history.py) seeded one fewer entry than the target, delivered the last event to the signed receiver and compared all stored ids and opening times, hourly totals, two pages and three points in history.

| Entries | Hourly response bytes | Bars in ms | First page in ms |
| ---: | ---: | ---: | ---: |
| 1000 | 991 | 25.365 | 15.462 |
| 10000 | 1002 | 98.109 | 19.062 |
| 100000 | 1013 | 977.932 | 40.809 |

`count` and `bars` must agree. Compare every `snapshots` id with its `targets` entry. `bar_bytes` counts uncompressed JSON for hourly buckets. Changing the covered hours changes the response size. Each duration includes one local API request through the fixture's private pipe. The older [capacity report](../../../specs/091-plugin-events/phase-9-capacity.json) records the original milestone build and the throughput windows. Its `milestone_bytes` measures a different response. Browser rendering, peak heap and the five-second visible refresh target still require a browser run.

Next [diagnose a blocked position](operations.md#reproduce-the-operator-check), or [stop the example](setup.md#finish-the-exercise).
