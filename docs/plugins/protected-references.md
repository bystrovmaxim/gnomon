# Protect an object another plugin uses

A reviewer attaches a published note to a task. Another member deletes the note from a draft and chooses **Publish**. Notes keeps the published version and the draft intact. The member can see the tasks they may read, remove the attachment in Tasks or restore the note in the draft. Publication succeeds once the last attachment has been released.

Use a protected reference when a record must stay available while someone else uses it. For a page that can disappear with its provider, use [an ordinary dependency](tutorial/17-depending-on-another-plugin.md). For a notification after a change, use [an event](../extensions/events/plugins.md). In this example the owner makes the deletion decision in its own database, even during an interruption in event delivery.

## Choose a contract

| Term | Example | Who supplies it |
| --- | --- | --- |
| Target | A published `note`, its public key and its current `lifetime` UUID | Notes |
| Source | A `task`, public key `42` and the lifetime of this task | Tasks |
| Relation | `attachment` | The consuming plugin's passport |
| Slot | `brief` and `support` can both point at the same note | Tasks stores a stable ID, key and version for each slot |
| Operation | One request to replace the brief, including any identical retries | Assign one UUID per user intent |
| Generation | The particular attachment created by this save | The SDK allocates a fresh UUID on every attach or replace |

A restored note with the same public key gets a new lifetime. Removing and reattaching the same note creates a new generation. These identities keep an old link from opening another object and a late release from unlocking a new attachment.

### Declare each side

Use Maxitor 4.27.0 or later in the 4.x series and `maxitor-plugin-sdk>=2.4,<3` in the backend package. Each participating wheel carries a format 7 passport, `sdk: 2` and its own `database.schema`. The installer adds the SDK tables specific to each role. Keep their names out of the plugin's schema. The fragments below show the relevant keys from real passports. Follow the links for complete files.

The [Tasks package](../../packages/maxitor/maxitor-core/tests/events_host/fixtures/reference_tasks/pyproject.toml) uses Python 3.12 or later, `aoa-action-machine[postgres,jwt]` for runtime storage and tokens, the AOA FastAPI adapter and HTTPX. Keep each plugin in its own environment. A dependency in the passport never requires importing the other plugin's Python package.

[Notes](../../packages/maxitor-plugin-template/src/maxitor_notes/maxitor-plugin.yaml) offers a named type. It knows nothing about which consumers might appear later. This plugin already requires the events extension for its own events.

```yaml
# Notes
passport: 7
id: io.github.bystrovmaxim.notes
name: notes
sdk: 2
requires:
  maxitor: ">=4.27,<5"
  node: ">=22"
dependencies:
  - extension: events
    version: ">=1.4,<2"
references:
  version: 1
  targets: [note]
```

[Tasks](../../packages/maxitor/maxitor-core/tests/events_host/fixtures/reference_tasks/src/reference_tasks/maxitor-plugin.yaml) works independently. When Notes is unavailable a user can still create and edit a task. No new note can be attached. Tasks also offers its own `task` type to other plugins.

```yaml
# Tasks
passport: 7
id: io.test.reference-tasks
name: reference_tasks
sdk: 2
requires:
  maxitor: ">=4.27,<5"
  node: ">=22"
dependencies:
  - id: io.github.bystrovmaxim.notes
    version: ">=0.22,<1"
    name: notes
    optional: true
references:
  version: 1
  targets: [task]
  uses:
    - owner: io.github.bystrovmaxim.notes
      target: note
      source: task
      relation: attachment
```

[Projects](../../packages/maxitor/maxitor-core/tests/events_host/fixtures/reference_projects/src/reference_projects/maxitor-plugin.yaml) requires Notes. Declare the installation source. Without Notes, an installation request returns HTTP 409 with `missing_dependency`. Keep the two packages separate.

```yaml
# Projects
passport: 7
id: io.test.reference-projects
name: reference_projects
sdk: 2
requires:
  maxitor: ">=4.27,<5"
  node: ">=22"
dependencies:
  - id: io.github.bystrovmaxim.notes
    version: ">=0.22,<1"
    source:
      pip: maxitor-plugin-template
references:
  version: 1
  uses:
    - owner: io.github.bystrovmaxim.notes
      target: note
      source: project
      relation: brief
```

[Calendar](../../packages/maxitor/maxitor-core/tests/events_host/fixtures/reference_calendar/src/reference_calendar/maxitor-plugin.yaml) uses two providers. A dependency on Tasks gives Calendar no authority over Notes. It declares each provider and each use separately.

```yaml
# Calendar
passport: 7
id: io.test.reference-calendar
name: reference_calendar
sdk: 2
requires:
  maxitor: ">=4.27,<5"
  node: ">=22"
dependencies:
  - id: io.github.bystrovmaxim.notes
    version: ">=0.22,<1"
    name: notes
    optional: true
  - id: io.test.reference-tasks
    name: reference_tasks
    version: ">=1,<2"
    optional: true
references:
  version: 1
  uses:
    - owner: io.github.bystrovmaxim.notes
      target: note
      source: calendar_entry
      relation: supporting_note
    - owner: io.test.reference-tasks
      target: task
      source: calendar_entry
      relation: related_task
```

### Check the releases

Run this example from the repository root with the SDK and PyYAML installed. It reads passports as data. The release comparison checks the provider identity and version range. `target_compatible` checks only the declared contract once the peer is known.

```python
# Check a reviewed use
from pathlib import Path

import yaml
from maxitor_plugin_sdk.compat import PluginPassport
from maxitor_plugin_sdk.references import (
    reference_declarations,
    reference_status,
    target_compatible,
)

fixtures = Path("packages/maxitor/maxitor-core/tests/events_host/fixtures")
tasks_file = fixtures / "reference_tasks/src/reference_tasks/maxitor-plugin.yaml"
notes_file = Path("packages/maxitor-plugin-template/src/maxitor_notes/maxitor-plugin.yaml")
tasks = yaml.safe_load(tasks_file.read_text())
notes = yaml.safe_load(notes_file.read_text())
consumer = PluginPassport.of(tasks)
owner = PluginPassport.of(notes)
use = consumer.references.uses[0]
assert target_compatible(reference_declarations(tasks), use, reference_declarations(notes))
assert reference_status(consumer, use, None) == "missing"
assert reference_status(consumer, use, owner) == "compatible"
assert reference_status(owner, use, consumer) == "undeclared"
```

For the package check, use a local Maxitor installation with the plugins extra and a wheel from the release you reviewed. The following commands use the [isolated test stand](../../specs/095-protected-plugin-references/quickstart.md#packaged-stand) after preparation. Set `RUN_DIR` to its absolute directory. Tasks, Projects and Calendar are private teaching fixtures outside the default marketplace.

```bash
export CORE=packages/maxitor/maxitor-core
export CORE_VERSION="$(cat "$RUN_DIR/core-version")"
export NOTES_WHEEL="$(cat "$RUN_DIR/references/notes-wheel-path")"
export FIXTURE="$CORE/tests/events_host/fixtures/reference_tasks"
"$RUN_DIR/host/bin/maxitor" plugin check "$FIXTURE" --core "$CORE_VERSION"
"$RUN_DIR/host/bin/maxitor" plugin check "$FIXTURE" --core "$CORE_VERSION" \
  --reference-owner "$NOTES_WHEEL"
```

The first check reports `unchecked (no owner evidence)` and the second reports `compatible`. Both exit 0 for Tasks. Repeat `--reference-owner` for another owner. A known mismatched optional release reports `incompatible (optional use inactive)`. Missing required evidence fails the check. An owner wheel counts only for a declared reference to that owner. A malformed wheel, missing declared schema or incompatible SDK requirement is an error. Supplying an ordinary plugin dependency without the `uses` entry gives no protected access. The gateway checks live authorization again on each request.

## Bind storage once

Use the same PostgreSQL connection for domain writes and the SDK operations local to that plugin. The owner and consumer may run on separate PostgreSQL servers. Neither opens the other's database. All inter-plugin operations use the core API and SDK through the gateway. Deletion checks stay inside the owner's transaction. The [measured cost](versioned-storage.md#measured-owner-guard-cost) includes the local lock and protection lookup.

A plugin resource derives directly from `PostgresStorage`. Its wrapper derives directly from `SqlStorageWrapper`. Decorate both with `@meta` and `@entities`. Include the SDK entities for each declared role once. Reuse the corresponding SDK methods by name on both classes. A nested action receives the wrapper, which cannot commit its parent's transaction. Its `get_wrapper_class()` returns `cls` so another nested action keeps the same connection.

The following excerpts show how the private Tasks package starts its [resource](../../packages/maxitor/maxitor-core/tests/events_host/fixtures/reference_tasks/src/reference_tasks/card_storage.py) and [wrapper](../../packages/maxitor/maxitor-core/tests/events_host/fixtures/reference_tasks/src/reference_tasks/card_storage_wrapper.py). Use the complete method lists in the linked files. The SDK checks these bindings at startup.

```python
# card_storage.py
@meta(description="Versioned cards, protected references and durable settlements")
@entities(*ENTITIES)
class CardStorage(PostgresStorage):
    @classmethod
    def get_wrapper_class(cls) -> type[CardStorageWrapper]:
        return CardStorageWrapper

    create_reference_source = ReferenceConsumerStorage.create_reference_source
    create_reference_slot = ReferenceConsumerStorage.create_reference_slot
    reference_source = ReferenceConsumerStorage.reference_source
```

```python
# card_storage_wrapper.py
@meta(description="Consumer and owner methods on the parent card transaction")
@entities(*ENTITIES)
class CardStorageWrapper(SqlStorageWrapper):
    @classmethod
    def get_wrapper_class(cls) -> type["CardStorageWrapper"]:
        return cls

    create_reference_source = ReferenceConsumerStorageWrapper.create_reference_source
    create_reference_slot = ReferenceConsumerStorageWrapper.create_reference_slot
```

For an owner, see the corresponding [Notes resource](../../packages/maxitor-plugin-template/src/maxitor_notes/storage/notes_storage.py) and [Notes wrapper](../../packages/maxitor-plugin-template/src/maxitor_notes/storage/notes_storage_wrapper.py). They bind `ReferenceOwnerStorage` and `ReferenceOwnerStorageWrapper` on the same connection as the Note entities and event receipt methods.

Keep each resource, wrapper, shared entity and standalone type in its own class-named Python file. Put an action with its `Params` and `Result` in the action's file. Put checks and decisions into the action's aspects, describe nested calls with `@depends` and declare the connection used by each action. Use `__init__.py` for exports. The SDK imports no consumer or owner package.

## Make an owner

1. Choose a stable public key. Allocate a fresh `ReferenceObject.lifetime` on first publication or reopening. Preserve it on ordinary edits. In the same transaction that creates the public record, call `store.create_reference_target` with the matching `ReferenceTargetCoreEntity`. Keep unpublished drafts outside this set.
2. Implement a member-authorized `BaseAction[ReferenceAccessParams, ReferenceAccessResult]` with your wrapper connected under `OWNER`. For `use` validate the right to attach. For `open` validate the current read right and return a `ReferencePanel` for a registered route. During a save the SDK also verifies the exact lifetime. See [NoteReferenceAccessAction](../../packages/maxitor-plugin-template/src/maxitor_notes/actions/note_reference_access_action.py).
3. Register handlers for every declared target, the private authentication coordinator and the existing storage binding. These lines come from [Notes startup](../../packages/maxitor-plugin-template/src/maxitor_notes/app.py). The SDK installs the owner routes under the plugin's organization API.

```python
from maxitor_plugin_sdk.references import (
    ReferenceAuthCoordinator,
    ReferenceRefusalError,
    reference_refusal,
    register_reference_routes,
)

register_reference_routes(
    adapter, passport=passport, storage=connections[NOTES_CONNECTION_KEY],
    auth=ReferenceAuthCoordinator.for_plugin(passport["id"], keys),
    targets={"note": NoteReferenceAccessAction}, panels=("/items/{item_id}/published",),
)
app = adapter.build(lifespan=lifespan)
app.add_exception_handler(ReferenceRefusalError, reference_refusal)
```

4. Guard every path that can make a public object disappear. Notes checks its publication clock, computes the final removal set, loads the current lifetimes and refuses incomplete evidence. It runs the following nested action under the same transaction for normal publication and rollback. Here `targets` is the full set of rows being removed. See [WriteNoteRevisionAction](../../packages/maxitor-plugin-template/src/maxitor_notes/actions/write_note_revision_action.py) for the preceding checks and error conversion.

```python
await box.run(GuardReferenceRemovalAction, GuardReferenceRemovalParams(
    organization_id=params.organization_id, owner_organization_plugin_id=owner, target_type="note",
    targets=tuple(ReferenceObject(type="note", key=row.target_key, lifetime=row.id) for row in targets),
    changed_at=datetime.fromisoformat(plan.moment),
), {OWNER: store})
```

The guard rejects an active reservation or confirmed use. Propagate refusal out of the transaction so the entire change rolls back. A live reference blocks a destructive publication even if the consumer is disconnected. The owner can still publish unrelated edits. When a former public key is restored, earlier generations continue to identify the old lifetime.

## Make a consumer

When creating a source object, also call `create_reference_source` and `create_reference_slot` in its local transaction. The [card creation action](../../packages/maxitor/maxitor-core/tests/events_host/fixtures/reference_tasks/src/reference_tasks/add_card_action.py) creates two independent slots for task attachments. Each starts at version 0. The UI reads the current source, relation and slot from the plugin before sending a change.

Provide two actions for each declared source type, both connected to the same wrapper under `CONSUMER`.

- [CardAccessAction](../../packages/maxitor/maxitor-core/tests/events_host/fixtures/reference_tasks/src/reference_tasks/card_access_action.py) uses `SourceAccessParams` and `SourceAccessResult`. It checks the member, the requested operation and the exact source lifetime. Return a visible title only when this reader has access.
- [WriteCardAction](../../packages/maxitor/maxitor-core/tests/events_host/fixtures/reference_tasks/src/reference_tasks/write_card_action.py) uses `WriteReferenceSourceParams` and `WriteReferenceSourceResult`. It performs the business edit inside the transaction that switches the slot and records outstanding work. Tasks also owns a target. Before removing a task it guards that lifetime against uses by Calendar.

The [Tasks backend](../../packages/maxitor/maxitor-core/tests/events_host/fixtures/reference_tasks/src/reference_tasks/app.py) connects these actions at startup. The variables below come from the reviewed plugin configuration and the same `PerCallConnection` used by the card actions. Import `references` from `maxitor_plugin_sdk` as `ref`. Use the verified original member credential for user calls. Keep the service key inside the backend.

Use the runner's `MAXITOR_PLUGIN_DSN`, `MAXITOR_GATEWAY_URL`, `MAXITOR_CORE_JWKS_URL` and `MAXITOR_PLUGIN_SERVICE_KEY` for the database, gateway, public keys and service identity. In the [fixture's authentication coordinator](../../packages/maxitor/maxitor-core/tests/events_host/fixtures/reference_tasks/src/reference_tasks/card_auth_coordinator.py), the verified member context carries `user.organization`, `user.user_id` and `user.credential`. The SDK checks the writable tab before mutations. Supply `transport=None` for the ordinary gateway.

```python
gateway = ref.ReferenceGateway(origin, PASSPORT["id"], service_key=secret, transport=transport)
bindings = ref.ReferenceBindings(
    passport=PASSPORT, storage=storage, storage_type=CardStorage, gateway=gateway, machine=runtime,
    access={SOURCE_TYPE: CardAccessAction}, writes={SOURCE_TYPE: WriteCardAction},
)
ref.register_reference_routes(
    adapter, passport=PASSPORT, storage=storage, consumer=bindings,
    auth=ref.ReferenceAuthCoordinator.for_plugin(PASSPORT["id"], keys),
    targets={name: CardTargetAction for name in DECLARED.targets}, panels=("/items",) if DECLARED.targets else (),
)
```

Pass `targets={}` and `panels=()` for a consumer without targets. Start `async with bindings.lifespan():` after opening the plugin pool and exit before closing it. This runs the SDK worker that resumes unsettled steps from PostgreSQL. Mount your member routes using `connections=bindings.connections`. The following are the fixture's routes. Use the standard delegated [gateway protocol](core-api.md#protected-reference-requests) between plugins.

| Member route in Tasks | SDK action | Input |
| --- | --- | --- |
| `POST /references/attach` | `AttachReferenceAction` | Source, relation, empty slot with version, operation ID, owner ID and target |
| `POST /references/replace` | `ReplaceReferenceAction` | Same fields with the current occupied slot and the replacement target |
| `POST /references/detach` | `DetachReferenceAction` | Source, relation, current slot and operation ID |
| `POST /references/remove` | `RemoveReferenceSourceAction` | Source and operation ID to retire all its slots together |
| `POST /references/open` | `OpenSavedReferenceAction` | Source, relation and current slot. The backend reads the stored target. |

### Attach and open

Use the real values returned by your source and target actions. For example, with `task` from `GET /items` and `target` from one row of `GET /selection?relation=attachment`, the fixture builds this body. The selection endpoint reads visible labels on demand and resolves each live target using the signed-in member's authority.

```python
from uuid import uuid4
from maxitor_plugin_sdk.references import AttachReferenceParams

slot = task["slots"][0]
request = AttachReferenceParams(
    source=task["source"], relation=slot["relation"], slot=slot["slot"],
    operation_id=uuid4(), target=target, owner=slot["owner"],
)
body = request.model_dump(mode="json")
```

The browser submits that JSON to `POST /p/reference_tasks/api/atlas/references/attach` through the host with the active tab's write headers. In one stand run the first save returned HTTP 200 and this result.

```json
{"operation_id":"5e9fbc47-3853-4b47-b40d-49e3a3966d8a","outcome":"saved","generation":"dfa48c79-fe03-43ff-9918-b29e58fd4172","slot_version":1}
```

Read the slot again before opening it. For a published note, `OpenSavedReferenceAction` returns `owner` set to `notes` and a `panel` with path `/items/{item_id}/published` and query `{"note":"<note key>"}`. Open that internal panel through the host. The owner checks read access again. A denied or stale lookup yields no note body, title or destination. The stored reference remains intact.

### Handle a refusal

- Two editors replace one slot at version 1. One receives `saved` and version 2. The other gets HTTP 409 `reference_slot_conflict`. Reload the slot and ask for a fresh decision. Independent slots can both advance.
- The network fails during submit. Retry the same operation ID with the identical body to learn the durable result. A changed request needs a new operation ID. Treat `pending` as uncertain. A `cancelled` operation can never turn into a late save.
- A member deletes a protected note in a draft. Publishing yields HTTP 409 `reference_in_use` with a `target_locator`. Offer the [authorized blocker lookup](core-api.md#protected-reference-requests). An empty list can mean that the editor cannot see the links or that a release is still in flight. After detaching in the consumer, allow recovery to deliver the release and retry publication. Only the owner can confirm that the object is free.
- A second use still exists, for example in Projects. The same publication remains blocked. Removing one slot leaves every other slot and generation intact.

Keep the editor's input private while the host rechecks access. In Notes, the publication and rollback forms use `usePrivateDraft` to retain the comment and the opaque target locator for the same tab. After access is confirmed, request the visible sources again. Never restore a saved list of source names or pass the private comment to someone following the editor. A follower can read the public panel and cannot change the attachment.

## Adopt an existing installation

Before switching on protection, identify the published targets and every live use in the affected organization. Supply a private domain inventory action under the held admission epoch. [InventoryPublishedNotesAction](../../packages/maxitor-plugin-template/src/maxitor_notes/actions/inventory_published_notes_action.py) enumerates published notes. A consumer adopting existing links supplies `ReferenceSlotImport` records reconstructed from its own authoritative data. Preserve identities and verify each target with the corresponding owner.

Have the operator follow the [controlled handover and restore procedure](../../packages/maxitor/tools/plugin-installer/README.md#protected-reference-maintenance). Hold affected writes during the final inventory, compare both sides and refuse a switch if any use cannot be accounted for. Do not silently adopt an empty set because a participant failed to answer. The [storage model](versioned-storage.md#protected-references) describes the second database layout and how a delayed confirmation is reconciled.

## Verify the integration

1. In the isolated organization, publish a note and attach it to a task and a private project. Check that editing the text still works. Open the link from each plugin to see the new published text.
2. Mark the note for deletion in a draft. Try to publish. Keep the HTTP 409 result and verify that both the previous revision and the draft remain. Check the visible sources as a reader without project access.
3. Remove the task attachment. Retry publication while the project still holds the note. It must fail again. Remove the project attachment, wait for the confirmed release and publish successfully.
4. Reopen the note from history. Its key may be identical. Check that its lifetime changed and an older link cannot open it. For an existing deployment, compare the original live-use inventory against every migrated slot before lifting the hold.

Follow the [packaged checks](../../specs/095-protected-plugin-references/quickstart.md#packaged-stand) with a fresh stand. Review the [prerequisites](../../packages/maxitor/maxitor-core/tests/events_host/reference_prerequisites.py), [blocked publication](../../packages/maxitor/maxitor-core/tests/events_host/reference_notes.py), [competing edits](../../packages/maxitor/maxitor-core/tests/events_host/reference_races.py) and [recovery](../../packages/maxitor/maxitor-core/tests/events_host/reference_failures.py) exercises. The test controls live only in the isolated stand. Never install the private fixtures in a production marketplace.

### Run one local author and operator check

Use the repository root, the synchronized `.venv` and a local Docker daemon. The [stand preparation](../../specs/095-protected-plugin-references/quickstart.md#packaged-stand) sets `RUN_DIR`, prepares the wheels and starts the stand. Keep that shell open. Run this shorter check after `start` when you want a single database layout without the cost matrix. Use only a stand you prepared explicitly for this purpose. The ownership checks reject a foreign directory, database overrides or remote Docker.

```bash
PYTHONPATH=packages/maxitor/maxitor-core .venv/bin/python -B - "$RUN_DIR" <<'PY'
import asyncio
import sys
from pathlib import Path

from tests.events_host import installation

root = Path(sys.argv[1])
installation.local_only()
state = installation.owned(root)
installation.bind_fixtures(root, references=True)

from tests.events_host import reference_maintenance
from tests.events_host.reference_case import ReferenceCase
from tests.events_host.reference_database import layout

async def run():
    async with layout(root, state, False) as host:
        await host.install_calendar()
        tasks = "reference_tasks"
        assert set(host.installations) == {"notes", tasks, "reference_projects", "reference_calendar"}
        async with ReferenceCase(root, host) as case:
            note = await case.note()
            item = case.item_id
            task = await case.create(tasks, "guide")
            saved = await case.attach(tasks, task, note)
            assert saved["outcome"] == "saved"
            await case.drain(tasks)
            await case.delete(item, note, 1)
            refused = await case.publication(item)
            assert refused.status_code == 409 and refused.json()["error"] == "reference_in_use"
            current = await case.item(tasks, "guide")
            assert current["slots"][0]["target"] == note
            await case.detach(tasks, current)
            await case.drain(tasks)
            published = await case.publish(item)
            assert published["number"] == 2
            print(refused.status_code, refused.json()["error"], published["number"])
            report = await reference_maintenance.check(case)
            assert report["adoption"] == "drained" and report["preflights"] == 5
            assert report["restore"] == ["one-sided held", "verified reopen"]
            print(report["adoption"], report["switches"], report["restore"], report["repair"])

asyncio.run(run())
PY
```

Look for `409 reference_in_use 2`. The first publication preserved the draft and the subsequent publication created revision 2. The [maintenance exercise](../../packages/maxitor/maxitor-core/tests/events_host/reference_maintenance.py) adds existing data, checks the held inventory twice for idempotent adoption, compares the copied records before switching forward and back, and keeps a one-sided restore held. Only verified evidence reopens it. Expect `missing`, `live` and `stale` to return 409. An exact `cancelled` result returns 200 with the owner's recorded reason. The test uses reviewed wheels and the real member and operator routes. Its private setup helpers belong to this checkout.

The context managers release this exercise's temporary participants and databases on exit. The shared stand stays available to other checks. After the last user of a stand you own has finished, run `uv run --frozen --extra dev python packages/maxitor/maxitor-core/tests/events_host/stand.py stop --root "$RUN_DIR"`. Keep its reports in a private directory and publish no runtime configuration.
