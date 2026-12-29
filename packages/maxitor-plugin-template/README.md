# Maxitor plugin template

This release pairs Notes 0.23.0 with Maxitor 4.28.0, SDK 2.5.0 and events 1.5.0. The [Notes walkthrough](../../docs/extensions/events/plugins.md) explains the event offers. A successful item change emits its fact after the storage transaction. An unchanged title adds nothing. Only item creation and rename are public offers. A draft edit identifies the editor, item and note without sending draft text. Two worker calls for one invitation leave one count. See [the receipt test](../../docs/plugins/tutorial/13-tests.md#event-receivers).

Notes (`notes`) keeps notes on its own items, organized like folders. It reports item and note changes through the events extension and counts accepted invitations. To start a new plugin, copy this package and change the names.

A Maxitor plugin is an independent application packaged as a wheel. It carries a passport, an AOA backend, Next.js sources and a table declaration. Maxitor builds the frontend with its own `@maxitor/panel`. The installer checks the dependencies and deploys each version once. It creates the schema `notes_<version>`, database user `plg_notes_<version>`, tables and version tables from `schema.yaml`, and the service key. The database user sees only its own schema. Core functions provide the organization lock, change time, watermark, membership and member names.

An organization administrator finds Notes in **Settings → Plugins**. The [local stand](../../docs/how-to/run-the-core-locally.md) adds this package’s wheel to its marketplace. Maxitor runs the backend and frontend in separate containers. The gateway serves the API at `/p/notes/api/<organization>/…` with the signed-in user’s identity. From this folder, run `maxitor-plugin-check .` to validate the plugin and `maxitor plugin check . --core 4.28.0 --extension events=1.5.0` to check compatibility.

## Protecting a published note

Notes 0.23.0 declares `references.version: 1` and `targets: [note]` in its [format 7 passport](src/maxitor_notes/maxitor-plugin.yaml). It offers published notes to any authorized plugin with a direct dependency and matching use. No consumer names appear in the Notes schema. The event offers remain separate.

[NotesStorage](src/maxitor_notes/storage/notes_storage.py) and [NotesStorageWrapper](src/maxitor_notes/storage/notes_storage_wrapper.py) bind SDK methods on the publication connection. [Startup](src/maxitor_notes/app.py) registers `NoteReferenceAccessAction` and the internal `/items/{item_id}/published` panel. A saved link checks read access again before opening the exact lifetime. Only the destination and the note key go back to the consumer.

[WriteNoteRevisionAction](src/maxitor_notes/actions/write_note_revision_action.py) opens a lifetime on first publication and keeps it across text edits. The user may delete a note from a draft. If publication or rollback would remove a protected lifetime, `GuardReferenceRemovalAction` refuses the whole change with HTTP 409 `reference_in_use`. The previous revision and draft survive. Remove the last attachment in the consumer, let it deliver the release, then publish again. Restoring a formerly closed note opens a fresh lifetime.

Follow the [author guide](../../docs/plugins/protected-references.md) for optional Tasks and required Projects examples, guarded calls, slot conflicts and opening a panel. For existing Notes data, bind [InventoryPublishedNotesAction](src/maxitor_notes/actions/inventory_published_notes_action.py) during [controlled adoption](../maxitor/tools/plugin-installer/README.md#protected-reference-maintenance). Verify the guard in [the Notes tests](tests/test_reference_guard.py).

## Remove Notes with a subscriber

Run the [packaged removal exercise](../../docs/plugins/tutorial/13-tests.md#run-the-packaged-exercise) to reproduce this example. The [sender case](../maxitor/maxitor-core/tests/events_host/removal_obligations.py) uses a disposable organization called Atlas, a writable administrator tab, the installer, Events, enabled Notes and the private [Optional observer](../maxitor/maxitor-core/tests/events_host/fixtures/optional_observer). The observer subscribes to item creation and rename. The test host controls when the receiver replies. For a hands-on exercise in Settings, see [Remove a plugin](../../docs/plugins/tutorial/15-in-an-organization.md#remove-a-plugin).

1. In **Settings → Plugins → Installed**, open **Details → Review removal** on Notes. Before confirmation, the host submits `ItemRenamedEvent` followed by `ItemAddedEvent`. The first confirmation returns HTTP 409 with `pending_events`. Notes stays enabled.
2. The observer records the rename receipt and increments its counter. While the host holds the reply, a new review shows one event awaiting confirmation and one waiting behind it. Use **Review delivery** to inspect the queue. Let both deliveries finish. The observer has now saved two results. Retrying the first decision returns HTTP 409 with `stale_review`.
3. Review Notes again. Verify Atlas, the release and the loss of drafts and past revisions. Type `notes` exactly and choose **Remove permanently**. The client sends `code`, `passport_id`, `installation_id`, `name` and the fresh `review` proof to `POST /api/v1/plugins/remove`. The accepted request returned HTTP 200.

```json
{"state":"removing"}
```

Access ends at acceptance and cleanup runs in the background. The observer keeps both delivered rows and its counter stays at two. In the separate restart case the installer resumed without a second confirmation and recorded one completion. Wait for the original installation under **Removed** before reinstalling. In the isolation case the fresh Notes installation opened with no items. The old gateway request returned 404 and the old confirmation returned 409.

### What the plugin author must protect

Maxitor erases the installation’s items, notes, drafts, revisions, version rows, invitation counts, receipts and reference records in every verified managed release. Shared deployments, other organizations, independent results and backups survive. The plugin owner handles any external data. An unverified earlier copy blocks removal.

The [wheel entry point](pyproject.toml) `maxitor.installation_writes` declares that Notes checks each write. In the same transaction, take the organization lock and recheck the original organization, installation, release and enabled period before changing data. A delayed request cannot write into a replacement installation even when it uses the same wheel. Follow the [item action](src/maxitor_notes/actions/add_item_action.py) and [invitation receiver](src/maxitor_notes/actions/invitation_accepted_action.py) when adapting these paths. Declare the entry point only after every write path, including recovery, enforces that check.

## Documentation

The current template requires Maxitor `>=4.28,<5`, `maxitor-plugin-sdk>=2.5,<3` and `events >=1.4,<2`. Draft state counts use `StatusDisk`, and Published comparisons use `changeFilterRows`, both supplied by the core's `@maxitor/panel`. All four comparison statuses keep their production SVG signs, including statuses absent from the selected interval.

Published rereads its content on a watermark update whenever its selected moment is Now, including Diff and the B panel of Side by side. Comparison remains read only: refresh eligibility depends on the selected moment, independently of edit eligibility. Explicit historical dates, including A, keep their snapshots. `web/tests/live-comparison.test.ts` exercises the actual refresh hook in all these modes.


- [Write a Maxitor plugin: a tutorial](../../docs/plugins/tutorial/index.md) — this template, chapter by chapter: copying it, its tables, reading, writing, the backend behind the gateway, its tests.
- [The plugin concept](../../docs/plugins/concept.md): the passport, the core as a node of the dependency graph and the one compatibility check, delivery, database roles and schemas, protected references between plugins, one sign-in, the frame with its tree, panel, canvas and controls, rooms, the lifecycle and the rules.
- [Versioned storage](../../docs/plugins/versioned-storage.md) — how tables, versions and time are kept so that any past moment reads by the same actions as the present.

## Files

| File | What it is |
|---|---|
| `pyproject.toml` | The `maxitor.plugins` entry point identifies the passport. The `maxitor.installation_writes` entry point declares guarded writes. |
| `src/maxitor_notes/maxitor-plugin.yaml` | The passport: id, name, version, required Maxitor version, dependencies on other plugins, backend, frontend, database, and the comparisons its pages can draw (`history.compare`). It declares no roles: the actions check the core's `member`. |
| `src/maxitor_notes/navigation.yaml` | The plugin's nodes in Maxitor's left tree: its section "Notes" in the root, under it one node per item from `list_items`, and under every item its Draft and its Published; and the address of each page — the tree only (navigation format 4), with `opens` on every node with children: the section is entered, an item expands. Each page gives its history to the time scale in its code (`PanelPage history`). |
| `src/maxitor_notes/foreign-keys.yaml` | The keys from a note's writer and a revision's publisher to the core's user of that account, as identifiers only; the installer creates them. |
| `src/maxitor_notes/schema.yaml` | The plugin's tables: `item`, what notes are written on, with a title unique in the organization; `note`, everyone's published notes; `note_change`, one note in one person's draft with its state and the published version it was made over; `revision`, the notes published at once. Maxitor builds each with its version table, the service fields, the keys and the indexes. |
| `src/maxitor_notes/app.py` | The passport's `backend.app`: the backend Maxitor's runner runs in a container of its own behind the gateway; every route lies under `/p/notes/api/{organization}` and is an action; a missing role answers 403, another organization's object 404. |
| `src/maxitor_notes/organization_auth_coordinator.py` | Checks the core's EdDSA token for this plugin by the core's JWKS (`MAXITOR_CORE_JWKS_URL`) and puts the address's organization into the context beside the person and the core's roles. |
| `src/maxitor_notes/membership.py` | The second lock: each action's `@access_decide` lets only a member of the organization of the address in — and, for an action about an item, only an item of that organization — and its main step finds the organization's id again. |
| `src/maxitor_notes/storage/notes_storage.py` | The plugin's own schema: a write is one transaction whose change time comes from the core's `change_time`; an edit or a deletion writes the person's own draft, never the published notes; publishing applies the whole draft and finds its conflicts by value, under the lock; a read is bound to one organization, one person and one moment, written through the SDK's moment condition, a moment later than the watermark refused. |
| `src/maxitor_notes/actions/` | Add and rename an item, and list the items at a moment for the tree's list node; add, edit and delete in the person's own draft, and give one change up; list an item's notes at a moment, or its bars over a stretch; publish the whole draft with its conflicts; the published notes and the draft at a moment; the writers for the page's author filter (Maxitor's list contract). |
| `src/maxitor_notes/history/` | What the core's time scale asks: the publications of a stretch as milestones of the kinds `published` and `rollback` (`list_note_history`) and one milestone's card as blocks (`note_milestone_card`); Published's and Draft's reading actions answer their bars at `history/` too, and `actions/rollback_publication_action.py` rolls back to a past publication as a new one. An item's notes are published together under a number with a draft between: the simplest model of a release; a lifecycle of every record is the plugin common data environment (bystrovmaxim/gnomon#106). |
| `src/maxitor_notes/events.py` | The typed events the actions write: an item added, an item renamed. |
| `src/maxitor_notes/notes_refusal_error.py` | The refusals and their HTTP answers: a moment not come, a note or an item changed since, a note deleted, a title taken, nothing to publish. |
| `graph.json` | The plugin's graph, generated by `./update-graphs.sh` from its code. |
| `web/` | The frontend: a Next.js application under `/p/notes` whose pages keep every view setting in their address and lie on the canvas — Draft with the person's changes in their states, the words that changed marked inside one text, the State filter, New note, Edit, Revert and publishing with its conflicts; Published read only, with the Authors filter, the revision's card, the marks of what waits in the draft and Edit in it. `web/app/[org]/notes/` holds what the pages share — the rules in `draft.ts` and the one marking in `marking.tsx` — and `web/tests/` the rules they decide without a browser. The wheel carries it as `maxitor_notes/web`, sources only: `package.json`, `package-lock.json` and the pages, without `node_modules` and `.next`. |

## Building a release

```bash
uv run --all-extras maxitor plugin build . --core 4.28.0
uv build
```

The first command builds the frontend the way Maxitor's installer will — in the core's builder image, with the core's `@maxitor/panel`, through its npm list, without a network — and prints the image or the first error; the second builds the wheel, which carries `web/` as sources. Maxitor builds them again when it installs the version, and again for every core it is upgraded to.

Notes 0.23.0 declares event offers and a subscription in its [format 7 passport](src/maxitor_notes/maxitor-plugin.yaml). Maxitor 4.28.0 also accepts the original Notes 0.18.0 on SDK 1. The [event subscription guide](../maxitor-plugin-sdk/README.md#checking-event-subscriptions) explains how an author can declare an offer or receiver.

The build also exports the [typed Notes events](src/maxitor_notes/events.py) into `maxitor_notes/event-contract.json`. In 0.23.0, `ItemAddedEvent` and `ItemRenamedEvent` belong to the organization's catalog. Both offer `business/info` to eligible subscribers. See the [ordinary observer example](../maxitor/maxitor-core/tests/events_host/fixtures/notes_observer/maxitor-plugin.yaml) for the two subscriptions.

The backend checks its installed SDK, registered receivers and typed catalog against the packaged evidence at startup. With recording enabled, [creation](src/maxitor_notes/actions/add_item_action.py) and [rename](src/maxitor_notes/actions/rename_item_action.py) bind the UUID returned by the membership check. Creation publishes the item id and title. A rename publishes the id and both titles. The text of a note stays in Notes. Saving the current title again adds no entry. The shared SDK submits the event to the core API. The item transaction can commit before the [central PostgreSQL queue](../../docs/extensions/events/index.md) records the event. See the [recovery exercise](../../specs/091-plugin-events/quickstart.md#phase-3-writer-recovery).

The organization journal can also record six changes to notes. After the storage commits, each action emits a typed event in the verified organization scope. The six types have no public offer. On a real edit, Notes sends the note id, item id and title, and the authenticated editor's id and name at the time of the change. The original writer may be a different member. The five other types carry no fields. Draft contents and revision comments stay in Notes. A rejected request, an unchanged edit or a repeated deletion or discard produces no event.

| Action | Journal event |
| --- | --- |
| [Add a note](src/maxitor_notes/actions/add_note_action.py) | `NoteAddedEvent` |
| [Edit a note](src/maxitor_notes/actions/edit_note_action.py) | `NoteEditedEvent` |
| [Delete a note](src/maxitor_notes/actions/delete_note_action.py) | `NoteDeletedEvent` |
| [Discard a draft change](src/maxitor_notes/actions/revert_note_change_action.py) | `NoteChangeRevertedEvent` |
| [Publish a revision](src/maxitor_notes/actions/publish_notes_action.py) | `NotesPublishedEvent` |
| [Restore a publication](src/maxitor_notes/actions/rollback_publication_action.py) | `PublicationRolledBackEvent` |

The [invitation receiver](src/maxitor_notes/actions/invitation_accepted_action.py) handles `InvitationAcceptedEvent` from the core. Its single service counter per organization starts at zero. The SDK records the receipt with the increment. A repeated delivery has no further effect, even after receipt cleanup. This action stores no invitation details and changes no items or notes. It works independently of the [organization journal](../maxitor-plugin-event-log/README.md).

From the repository root, run `uv run python -m maxitor_notes.build_graph --event-contract 0.23.0` to inspect the same evidence. The exporter creates the adapter without entering the database lifespan. It derives the payload from the serialized event type. Keep the passport and package versions in sync when preparing a release.

### Following a colleague

Try [Notes to Users and back](../../docs/plugins/tutorial/12-presence-and-following.md). The example uses two people and three tabs. One of Boris’s tabs receives `403 following_read_only` for an edit that his independent tab can save. It runs with a local responder and leaves the stand untouched.

The [backend](src/maxitor_notes/app.py) protects every mutation through the write coordinator. It reports that capability with `follow-contract`. The [anchor action](src/maxitor_notes/actions/read_follow_anchor_action.py) checks an individual note or revision against the caller’s view. See the [API reference](../../docs/plugins/core-api.md#follow-support-and-record-access) and [ownership rules](../../docs/plugins/responsibilities.md).

### Following a Notes card

Draft and Published resolve shared cards from the records loaded for the viewer. The plugin checks current organization and item access at `follow-anchor`. A draft note must occur in that viewer’s own draft at the selected moment. A published note or revision must occur in the corresponding published snapshot.

Notes 0.18.0 supports leadership hand-over on Maxitor 4.17. When another user takes the lead during an edit, the former leader can stop following, return to that item's Draft or Published view and recover the open note, publication or rollback form. The form is submitted only by an explicit action.
