# maxitor-plugin-sdk

SDK 2.5.0 reads core passport 2 and plugin passports 3–7. The [publisher and receiver guide](../../docs/extensions/events/plugins.md) follows a committed change through `accepted` and `received`. Ordinary subscriptions select offered combinations. Handle new event names when using `events: any`. The approved journal gets all declared plugin fields. Action state, private credentials and rendered log lines stay out of delivery.

File formats and compatibility checks for Maxitor, plugins and core extensions.

| Module | What it holds |
|---|---|
| `maxitor_plugin_sdk.schemas` | The JSON schemas of a plugin's files: the passport `maxitor-plugin.yaml` (format 3 carries frontend sources, 4 adds core extension requirements, 5 adds event declarations, 6 adds optional plugin dependencies and 7 adds protected references), `navigation.yaml` (format 4: the tree and the way each node opens; format 2 and a node declaring `history`, `room` or `controls` are refused by name, and so is a node with children and no `opens`, or a node without children that says it, the node named) and `foreign-keys.yaml`; the history a page's actions answer the time scale, `history-2.schema.json` (format 2: milestones of the kinds a page declares, a card of blocks). |
| `maxitor_plugin_sdk.extensions` | The [extension passport schema](src/maxitor_plugin_sdk/schemas/extension-passport-1.schema.json), wheel inspection and checks of socket requests against the selected core. |
| `maxitor_plugin_sdk.core_target` | Selects the installed Maxitor distribution or an explicit local wheel and reads its version, passport and optional socket catalog. |
| `maxitor_plugin_sdk.references` | [Protected object types and uses](#protecting-a-published-object), local storage methods, authorization, actions and recovery. |
| `maxitor_plugin_sdk.events` | Export and compare typed event contracts from [graph 2.1](../open-gnomon-protocol/README.md). |
| `maxitor_plugin_sdk.checks` | One plugin's files against their schemas, and the rules across fields a schema cannot express. |
| `maxitor_plugin_sdk.compat` | Compatibility of plugins with the core, other plugins and extension releases. |
| `maxitor_plugin_sdk.follow_guard.FollowGuard` | After checking the signed token and its route organization, call `await guard.refusal(bearer, organization)` before a user mutation. Construct the guard with the trusted core JWKS URL and the plugin audience. A return value of `None` admits the tab to the action’s ordinary access checks. |
| `maxitor_plugin_sdk.roles` | The core's roles a plugin's actions check: `MemberRole`, `AdministratorRole`, `ServiceRole`, and `CORE_ROLES` for a token coordinator's registry. A plugin declares no roles of its own; the check refuses a passport with `roles` and a node asking for anything but `member` or `administrator`. |

## Guarding installation writes

For a managed plugin on Maxitor 4.28, declare the SDK 2.5 [write guard](../../docs/plugins/concept.md#guarding-writes). Keep the original installation identity through the request, event or recovery step. Check it under the transaction lock on the same connection that saves the change. A later installation can reuse the organization and plugin name, but it has a new identity. A stale operation must stop before writing to it.

Follow the [storage example](../../docs/plugins/versioned-storage.md) and [test removal](../../docs/plugins/tutorial/13-tests.md#test-organization-removal) against populated versions, drafts and receipts. External systems remain the author's responsibility.

## Protecting a published object

[The full guide](../../docs/plugins/protected-references.md) follows a task attached to a published note, from declaration to recovery. Use [passport 7](src/maxitor_plugin_sdk/schemas/plugin-passport-7.schema.json), `sdk: 2`, `requires.maxitor: ">=4.28,<5"`, a package requirement within `maxitor-plugin-sdk>=2.5,<3` and a declared `database.schema`. A plugin may own targets, consume them or do both.

- Declare `references.version: 1` and the public types in `targets`. A consumer declares a direct dependency and a `uses` entry with `owner`, `target`, `source` and `relation`. An optional dependency lets the plugin operate independently. A required dependency blocks installation when absent.
- Use `reference_declarations` to read a validated document and `reference_status` to compare the consumer with a reviewed provider. The [working Python example](../../docs/plugins/protected-references.md#check-the-releases) shows `missing`, `undeclared` and `compatible`. Check wheel evidence with `maxitor plugin check . --core 4.28.0 --reference-owner "$NOTES_WHEEL"`. An otherwise valid optional use may remain inactive.
- Bind [owner](src/maxitor_plugin_sdk/references/storage/reference_owner_storage.py) and [consumer](src/maxitor_plugin_sdk/references/storage/reference_consumer_storage.py) methods directly on the plugin's AOA PostgreSQL resource and matching wrapper. Keep each class in its own file. Use the [matching entity sets](../../docs/plugins/protected-references.md#bind-storage-once). Runtime bindings require the plugin's PostgreSQL dependencies. Passport checks work without an open database.
- Register `register_reference_routes` with `ReferenceAuthCoordinator`. For an owner, guard publication and rollback with `GuardReferenceRemovalAction`. For a consumer, create [ReferenceBindings](src/maxitor_plugin_sdk/references/reference_bindings.py) and enter `bindings.lifespan()` inside the storage pool lifespan. The SDK handles reservation, confirmation, cancellation, release and restart. Business access and writes remain plugin actions.
- Use `OpenSavedReferenceAction` to open a registered internal panel after checking the current reader and lifetime. Handle `reference_slot_conflict` by refreshing the slot. If the owner refuses deletion with `reference_in_use`, keep the draft and use the [reader-scoped lookup](../../docs/plugins/core-api.md#show-a-member-what-blocks-deletion).

For an existing installation, [inventory both sides under a hold](../maxitor/tools/plugin-installer/README.md#protected-reference-maintenance) before switching. A new empty table cannot establish that the old release had no attachments.

## Comparing event contracts

A wheel's `event-contract.json` records `producer`, `version`, `graph_version` and `graph_sha256`. The digest covers the full graph serialized as UTF-8 JSON with sorted object keys, no extra whitespace and no terminal newline. `catalog` describes typed organization events. `capture` records the release's support for recording them. Only entries in `events` expose a public payload for specific channel and level pairs. `receivers` records the local actions, roles, envelopes and selectors that the adapter exposes.

Read two contracts from the same writer as data. For example, from the root of a checkout with two Notes wheels in the current directory, run the following in Python.

```python
import json
from zipfile import ZipFile

from maxitor_plugin_sdk.compat import event_refusals
from maxitor_plugin_sdk.events.contract_changes import contract_changes


def read_contract(path):
    with ZipFile(path) as wheel:
        return json.loads(wheel.read("maxitor_notes/event-contract.json"))


old = read_contract("older.whl")
new = read_contract("newer.whl")
print(contract_changes(old, new))
print(event_refusals(old, new))
```

`contract_changes` reports the affected name and field or channel/level pair even across a major release. `event_refusals` returns an empty tuple for compatible additions and for a major increase. Removing a public field, changing its wire type or making it mandatory requires a major increase.

`project_payload(payload, source_schema, receiver_schema)` validates every source field, selects the fields understood by an older typed receiver and validates its closed input. Pass `None` as the receiver schema only for an event-name wildcard. A wildcard for channels or levels alone keeps the named input.

## Authorizing an edit during Follow

A page uses `tabWriteHeaders()` at send time. After authenticating the gateway token and matching the organization, call `await FollowGuard(jwks_url, passport_id).refusal(bearer, organization)` before writing. Only `None` allows the action to continue to its ordinary authorization checks. Translate `following_read_only` and `tab_write_refused` into a refusal before touching storage. A malformed response or an unavailable core must leave the data unchanged.

A plugin advertises its write protection through `follow-contract`. Use `follow-anchor` to authorize an individual record at the requested moment. See [the two reads and their results](../../docs/plugins/core-api.md#follow-support-and-record-access), [who owns each decision](../../docs/plugins/responsibilities.md) and [the two-tab test](../../docs/plugins/tutorial/12-presence-and-following.md#run-the-same-write-in-both-tabs).

## Reviewing an extension wheel

The `maxitor[plugins]` extra provides the command. Set `--core` to the intended release. An explicit `--core-wheel` takes precedence over the installed distribution and must match that release.

```sh
maxitor extension check probe.whl --core 4.23.0 --core-wheel test-core.whl
```

The SDK reads `maxitor-extension.yaml` from the package that owns the `maxitor.extensions` entry. For a socket named `probe-read`, `[version]` requests the version read and `{}` requests only the connection. Both require the core to list the extension as a consumer. The standard 4.23.0 catalog declares `events-accept` for the `events` extension.

Compare the printed SHA-256 and requested access with the release you intend to approve. The checker reads Python sources without importing them. Only `maxitor.core.extension_api` and its descendants are public to extensions. Static review cannot guarantee isolation once trusted code runs in the core.

Exit 0 means the package passed review. Exit 1 names a refused wheel, target or request. Exit 2 indicates a usage error, a missing extra or a version that requires an explicit core wheel.

### Deciding access for a set of extensions

`maxitor_plugin_sdk.extensions.catalog.decide_grants(target, passports, approvals)` checks all requested connections together. Each identity needs its own approval, including for a connection with no reads. The result contains only rights that the extension requested, the operator approved and the core offers to that identity.

For example, a socket lists `probe` and `probe_peer` as consumers. The first requests and receives `[version]` and the second requests and receives `{}`. Capacity two admits both, with the version read available only to `probe`. Capacity one refuses the entire set and names both consumers in the same order regardless of input order. An empty set is valid.

## Reviewing the deployment inputs

The [administrator profile](src/maxitor_plugin_sdk/schemas/extension-profile-1.schema.json)
pins the digest of a local [core release manifest](src/maxitor_plugin_sdk/schemas/core-manifest-1.schema.json).
The manifest lists the core and its entire dependency set. The profile lists the
extension wheels and each extension's approved sockets. Changing the wheel digest
alone cannot approve an additional read.

The installer writes a public [selection lock](src/maxitor_plugin_sdk/schemas/extensions-lock-1.schema.json).
`maxitor_plugin_sdk.extensions.lock.read_lock(raw)` validates its UTF-8 bytes and
returns the core fingerprints, generation and ordered releases. Secret values and
references stay out of this file. The [operator guide](../maxitor/tools/plugin-installer/README.md#preparing-core-extensions)
explains how setup selects a generation and retries a failed update.

## Checking one plugin's files

```bash
maxitor-plugin-check path/to/plugin
```

It prints each problem and exits with 1, or prints nothing and exits with 0.

### Select the core for a project check

Use `maxitor[plugins]` for a compatibility decision in addition to file validation. From the repository root, with Maxitor 4.28.0 installed and the [test targets](../../docs/how-to/run-the-core-locally.md#run-a-core-extension) in `$RUN_DIR`, try the current format 7 Notes template.

```bash
PROJECT=packages/maxitor-plugin-template
maxitor plugin check "$PROJECT" --core 4.28.0 --extension events=1.4.0
maxitor plugin check "$PROJECT" --core 4.21.1 \
  --core-wheel "$RUN_DIR/targets/maxitor-4.21.1-py3-none-any.whl"
```

Expect `the plugin fits maxitor 4.28.0` from the installed build. SDK 2 rejects the 4.21.1 wheel with `passport must be format 2`. A different release without its wheel exits 2. A missing file or an incompatible target exits 1. Both author checks keep an explicit wheel authoritative even at the installed version. `maxitor plugin build` uses the installed core.

## Recording an organization event

The [machine factory](src/maxitor_plugin_sdk/events/machine.py) keeps the ordinary console and configured AOA loggers. Enter its async context once for the process lifetime. A disabled writer opens no files. For an active plugin, check the packaged contract against the loaded adapter before serving. Bind the organization UUID from the verified address and call the usual AOA logger once.

```python
from maxitor_plugin_sdk.events.event_record import organization_scope

with organization_scope(organization_id):
    await box.info(Channel.business, "Item added", ItemAddedEvent(item_id=item_id, title=title))
```

The SDK looks up the concrete event and its channel and level. SDK 2.1 includes the declared fields of plugin events even without a public offer. A current organization journal grant permits these fields, with the same credential checks and email masking as public delivery. An ordinary subscription still requires an exact offer. Omit private data from event types. Fieldless events keep their metadata. A missing organization produces no delivery record. Do not submit the rendered message, request parameters or state.

The SDK sends the event to the core API with the plugin's own service identity. The [events extension](../../docs/extensions/events/index.md) commits the record in PostgreSQL. The logger waits up to one second for a reply. While the process is alive, the SDK retries unconfirmed ids within a bounded memory buffer. A business change can survive a crash before the queue commits. After commit a retry returns the original decision. See the [writer exercise](../../specs/091-plugin-events/quickstart.md#phase-3-writer-recovery) and [operator settings](../../specs/091-plugin-events/contracts/operations.md#operator-settings).

The sender also reports [writer health](../../docs/extensions/events/index.md#diagnose-a-writer) to `POST /api/v1/events/health` through the existing process credential. The SDK sends counts and pending volume independently of the event submission loop. A failed health call leaves the outstanding events and the latest alarm intact. Plugin authors need no reporting task or queue schema.

## Checking event subscriptions

Maxitor 4.23.0 uses SDK 2. Its format 2 core passport lists `plugin_sdk_majors: [1, 2]`. A format 3 or 4 plugin can use either SDK in its own backend. An SDK 1.x plugin without `event-contract.json` remains usable with ordinary logging. The journal cannot recover events for that release. An SDK 2.x wheel includes the projection even when its public offer set is empty.

Use [plugin passport 5](src/maxitor_plugin_sdk/schemas/plugin-passport-5.schema.json), 6 or 7 to declare events. All three support the core and required direct writers. Formats 6 and 7 also support [an optional direct writer](#checking-an-optional-event-source). Set `sdk: 2`. The format 5 example below uses `maxitor-plugin-sdk>=2.0,<3`. For format 7 use `maxitor-plugin-sdk>=2.5,<3`. The following fragment subscribes an observer to a direct writer.

```yaml
dependencies:
  - extension: events
    version: ">=1,<2"
  - id: run.aoa.maxitor.notes
    version: ">=0.4,<2"
    source: {pip: maxitor-notes}
events:
  receives:
    - from: run.aoa.maxitor.notes
      events: [ItemAddedEvent]
      channels: [business]
      levels: [info]
      receiver: /events/created
```

The example uses the [test writer and observer](../maxitor/maxitor-core/tests/test_event_admission.py). The [Notes passport](../maxitor-plugin-template/src/maxitor_notes/maxitor-plugin.yaml) offers `ItemAddedEvent` and `ItemRenamedEvent` on `business/info`. The [observer fixture](../maxitor/maxitor-core/tests/events_host/fixtures/notes_observer/app.py) accepts these types without importing Notes. For your project use its own `graph.json` or the exported `event-contract.json` beside the passport. Name each writer wheel relative to the catalog. Generate the digest from the bytes under review.

```bash
python - <<'PY'
import hashlib
import json
from pathlib import Path

wheel = Path("notes.whl")
record = {
    "id": "run.aoa.maxitor.notes",
    "version": "0.4.0",
    "wheel": wheel.name,
    "sha256": hashlib.sha256(wheel.read_bytes()).hexdigest(),
}
Path("catalog.json").write_text(json.dumps({"releases": [record]}))
PY
maxitor plugin check ./observer --core 4.23.0 --extension events=1.0.0 --event-catalog catalog.json
```

Repeat `--event-catalog <path>` to add releases. Use `id: core` and a Maxitor wheel for each additional core target. You can supply `"active": {"events": "1.0.0"}` in a catalog in place of `--extension events=1.0.0`. With `"selected": {"events": "2.0.0"}` the example fails with `extension_range` because the planned update falls outside `>=1,<2`.

For a required writer, every explicit event, channel and level combination must occur together in every known release in range. A wildcard accepts future values. Declare a POST action at `/p/observer/api/{organization}/events/created` for `EventsRole` alone. A named event uses `ReceivedEvent[E]` with a local closed payload model. An event-name wildcard uses `ReceivedAnyEvent`. Overlaps on a single action require every declared input. When both match, `envelope_kind: any` preserves all validated fields. Distinct actions on an overlap fail review in either order.

Only the reviewed `maxitor-plugin-event-log` package can request `events.journal` for organization scope. Its `JournalEvent.fields` carries the plugin's validated JSON object. The core supplies metadata alone. Approval belongs to one installation and wheel digest. Offline review cannot approve a journal, deliver an event or write to the Now scale.

## Receiving organization events

Use the [receiver guide](../../docs/extensions/events/index.md#receive-one-event-safely) for the full flow. Wire [ReceiverAuthCoordinator](src/maxitor_plugin_sdk/events/receiver_auth_coordinator.py) into the delivery route with the expected recipient, runner-provided `MAXITOR_PLUGIN_RELEASE` and `MAXITOR_EVENTS_GENERATION`, declared path, core public keys and trusted organization lookup. The journal also supplies its current approval lookup. Apply [`@event_receiver`](src/maxitor_plugin_sdk/events/receiver_access.py) directly to the action class. It adds the role check and object access decision.

For a PostgreSQL subscriber, the installer automatically adds `event_receipt_marks` and `handled_events` with [with_receipts](src/maxitor_plugin_sdk/plugin_schema.py). These names are reserved. Leave both tables out of `schema.yaml`. Use one [HandledEventsStorage](src/maxitor_plugin_sdk/events/handled_events_storage.py) resource for the local change and the receipt. In a guarded transaction use [ClaimEventAction](src/maxitor_plugin_sdk/events/handled_events.py) after authorization. Apply the effect only when the claim permits it and commit the receipt and effect together. See the [complete receiver example](../../docs/extensions/events/plugins.md#receive-one-event-safely). Receivers in one organization share the saved position across routes. A plugin using private storage must supply durable duplicate protection itself.

With an active writer and its [handover](../../specs/091-plugin-events/contracts/delivery.md#upgrading-a-writer) enabled, wrap each affected write in `async with machine.handover.operation(str(organization_id))`. The [handover controller](src/maxitor_plugin_sdk/events/writer_handover.py) waits for operations in that organization to finish, then requires confirmation of outstanding submissions before the version switch.

For a managed plugin, call `ReceiverAuthCoordinator.for_plugin(passport["id"], receiver, keys)` and use that coordinator only for the worker POST. It takes the expected release and generation from the runner. The signed organization code must match the address. The organization UUID comes from the verified identity. See [Notes registration](../maxitor-plugin-template/src/maxitor_notes/app.py) and [its atomic counter](../maxitor-plugin-template/src/maxitor_notes/actions/invitation_accepted_action.py).

The [Event Log package](../maxitor-plugin-event-log/README.md) alone uses the organization journal. A current administrator and a new core check are required for each read, including a page of older events and activity bars.

## Checking an optional plugin dependency

Use [passport 6](src/maxitor_plugin_sdk/schemas/plugin-passport-6.schema.json) with SDK 2 and a core that lists 6 in `reads.plugin-passport`. For the current toolchain, use `maxitor-plugin-sdk>=2.5,<3`. This fragment declares a provider called `catalog` whose ID ends in `inventory`.

```yaml
passport: 6
sdk: 2
requires:
  maxitor: ">=4.25,<5"
dependencies:
  - id: org.example.inventory
    name: catalog
    version: ">=2.1,<3"
    optional: true
```

Run `maxitor plugin check . --core 4.28.0` from the consumer project. An otherwise valid project passes with no provider present. Omit `source` or retain a valid locator as metadata. The checker never downloads an optional provider. Keep it out of Python dependencies. The checker uses the declared pip name and explicitly supplied local wheels to identify plugin distributions.

Before serving a format 6 or 7 release, the runner also inspects installed distributions for a second `maxitor.plugins` entry point or plugin passport. This catches names that the offline checker could not identify. An erroneous Python requirement may already have fetched a package by that point. The [migration walkthrough](../../docs/plugins/tutorial/17-depending-on-another-plugin.md#check-the-packages) checks source, wheel and a required variant against a local catalog.

An API-only dependency needs no navigation entry. A page under `catalog:item` uses the exact declared short name. The checker validates the local branch even when the provider is absent. The selected parent supplies inherited keys. An SDK 2 wheel must include `event-contract.json` even with no event declarations.

### Checking an optional event source

Use passport 6 and SDK 2.3 or later to check an optional receiver. Target Maxitor `>=4.26,<5` and require the events extension `>=1.5,<2`. Put `optional: true` on the direct plugin dependency. Use the full provider ID in `events.receives[].from`. The dependency alone grants no delivery rights.

Follow [chapter 17](../../docs/plugins/tutorial/17-depending-on-another-plugin.md#subscribe-to-an-optional-provider) to build the private examples and the Notes catalog. In that practice directory, compare the same standalone project twice.

```bash
maxitor plugin check optional/standalone/project --core 4.28.0 --extension events=1.5.0
maxitor plugin check optional/standalone/project --core 4.28.0 --extension events=1.5.0 --event-catalog catalog.json
```

Both commands exit 0. Without Notes, both declarations are `pending`. With the verified Notes 0.23.0 wheel they are `compatible`. An undeclared writer, invalid receiver or missing required writer still fails. The mixed example also needs the separate `io.test.optional-writer` wheel. Supply `--event-catalog optional/writers.json` alongside the Notes catalog and enable that required writer before installing the mixed observer.

[`review_subscriptions()`](src/maxitor_plugin_sdk/events/subscription.py) returns a result per optional rule and known release. An `incompatible` rule explains its mismatch and stays inactive. Choose [separate rules](../../docs/plugins/tutorial/17-depending-on-another-plugin.md#choose-one-list-or-separate-rules) for independent features. Put names in one list when the receiver needs all of them from the same release. The entire list must match its public offers and field types.

The administrator reviews actual access in each organization. Delivery starts when the connection becomes eligible. A [gap in coverage](../../docs/plugins/tutorial/17-depending-on-another-plugin.md#check-the-gap-and-return) stays a gap even if an event written during it arrives after reconnection.

For offline simulation, pass the proposed set to `decide`. Only an exact ID, name and matching version complete an optional edge. A cycle refusal includes the closed path. A local check gives no runtime permissions.

### Checking a live connection

A backend can ask whether its own declaration is active in the current organization. Pass the verified organization code and the original bearer received by this backend, without the `Bearer ` prefix. Create one `GatewayClient` per request. The runner sets `MAXITOR_GATEWAY_URL`. The client sends no browser cookie and follows no redirects.

```python
from maxitor_plugin_sdk.availability import AvailabilityError, GatewayClient


async def inventory_state(organization: str, bearer: str) -> str:
    gateway = GatewayClient(organization, bearer)
    try:
        status = await gateway.availability("org.example.inventory")
    except AvailabilityError as error:
        if error.retryable:
            return "retry"
        raise
    if not status.available:
        return "standalone"
    return "item-page" if status.attachments.get("summary") else "api-only"
```

`Availability.available` describes the direct connection. `attachments` maps the consumer's local attachment IDs to booleans. For example, `{"available":true,"attachments":{"summary":false}}` means you can try the provider's API while its item page is absent. An API-only declaration has an empty map. The four cases of an absent, disabled, incompatible or unapproved provider all yield `false` with every declared attachment set to `false`.

The [Core API examples](../../docs/plugins/core-api.md#discover-a-connection) use the same client with Dashboard. For example, `await gateway.availability("io.github.bystrovmaxim.notes")` sends `POST /api/v1/gateway/availability` with `{"organization":"atlas","provider_id":"io.github.bystrovmaxim.notes"}`. A connected release can return `Availability(available=True, attachments={"item-dashboard": True})`. Only the administrator sees diagnostic reasons.

`AvailabilityError.status` carries the status code. `retryable` covers 408, 429 and 5xx, including 502 for transport or response validation failures. A 401 requires a fresh original bearer. A 404 can mean the caller never declared this ID. Keep a temporary failure separate from a disabled feature. The provider still checks the requested operation and item. Send the original bearer through the runner's gateway for each call, as in [the backend example](../../docs/plugins/tutorial/17-depending-on-another-plugin.md#read-as-the-current-member). For example, a backend can call `GET /p/notes/api/atlas/lists/list_items` under `MAXITOR_GATEWAY_URL`. Keep the verified organization and the same subject on retry. The proxy owns `/pass` and `/exchange`. The shell owns `/panel-open`. The runner verifies each delegated request before dispatch. An exchanged credential cannot start another exchange.

If an attached item becomes inaccessible, clear the data and use the panel's `usePageUnavailable()` hook. The `panel.pageUnavailable` message carries the exact path and item scope for a fresh host check. For a temporary outage offer Retry. See [authorization responsibilities](../../docs/plugins/responsibilities.md#connecting-two-plugins).

## Declaring extension requirements

Passport format 4 adds an entry with exactly `extension` and `version` under
`dependencies`. Required plugin entries still require `id`, `version` and
`source`. In formats 6 and 7, omitting `optional` or setting it to `false` keeps that behavior.
An extension entry never accepts the flag. A target may appear once per kind. Format 3 keeps its existing shape.
See the [mixed example](../../docs/plugins/compatibility.md#requiring-a-core-extension).

## Deciding compatibility

Both `decide(core, plugins, *, extensions=())` and
`decide_change(core, installed, change, *, extensions=())` accept an iterable of
`Release` values from `maxitor_plugin_sdk.extensions.release`. The optional
third argument of `Release` is the verified core range. Duplicate extension IDs
raise `ValueError`. `PluginPassport.of` separates plugin dependencies from
`extension_requirements`. Only plugin edges participate in cycle checks.

```python
from maxitor_plugin_sdk.compat import PluginPassport, decide
from maxitor_plugin_sdk.core_target import select_core
from maxitor_plugin_sdk.extensions.release import Release
from maxitor_plugin_sdk.extensions.requirement import Requirement

core = select_core("4.28.0").passport
plugin = PluginPassport("org.example.tags", "1.4.0", ">=4.22,<5", 1,
                        {"plugin-passport": 4},
                        extension_requirements=(Requirement("probe", ">=1.0,<2"),))
assert decide(core, [plugin], extensions=[Release("probe", "1.1.0")]) == []
refusal, = decide(core, [plugin])
assert (refusal.kind, refusal.extension, refusal.required, refusal.actual) == (
    "extension_missing", "probe", ">=1.0,<2", None
)
```

The two functions return all refusals. An empty list means every requirement fits.

| Kind | When |
|---|---|
| `format` | A plugin writes a file in a format the core does not read. |
| `core_range` | The core version falls outside a plugin or extension's range. |
| `extension_missing` | The inventory lacks the required extension. |
| `extension_range` | The extension exists and its version falls outside the declared range. |
| `two_versions` | Two versions of one plugin in one installation. |
| `cycle` | Plugins depend on each other in a circle. |
| `sdk_major` | The core does not list the plugin SDK major, or the passport format requires a different major. |
| `dependency` | A required dependency is missing or incompatible, or an attachment uses an undeclared or ambiguous name. An absent optional provider alone never blocks a release. |

A core describes itself with its passport, `GET /api/v1/core/passport`; a plugin with `maxitor-plugin.yaml`. `maxitor plugin check <path> --core <version>` puts both together.
