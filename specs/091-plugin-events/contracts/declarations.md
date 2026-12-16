# Release, graph and subscription contracts

[Plan](../plan.md) · [Specification](../spec.md) · [Authority](authority.md)

## Independent distributions

A repository checkout supplies sources. Installation selects independently versioned wheels. Preserve each wheel's metadata, entry point, tests, changelog, graph and version file. A plugin never imports another plugin or bundles an extension. Only Maxitor supplies the frame.

| Distribution and entry point | Packaged contract | Who chooses the release |
| --- | --- | --- |
| `maxitor-extension-events`, `maxitor.extensions` key `events` → `maxitor_events:bind` | `maxitor-extension.yaml`, forward SQL, public binding, worker and private delivery model. No frontend. | Platform administrator by complete setup profile |
| `maxitor-plugin-template`, `maxitor.plugins` key `notes` → `maxitor_notes` | Existing Notes backend, declarations, navigation, declared storage and frontend sources, plus the invitation receiver | Organization administrator |
| `maxitor-plugin-event-log`, `maxitor.plugins` key `event_log` → `maxitor_event_log` | Read-only page, activity bars on Now, navigation, storage declaration and one journal receiver | Organization administrator, with separate approval for this release |
| `maxitor-plugin-sdk` | Shared declarations, compatibility checks, logging, service client and receiver contracts. No plugin or extension entry point. | Python dependency of the relevant distributions |

The local example uses Maxitor 4.23.0, `maxitor-plugin-sdk` 2.1.0, `events` 1.4.0, Notes 0.21.0 and Event Log 1.3.0. Notes now requires the extension, which changes its installation contract. Keep the original Maxitor 4.22.0 and Notes 0.18.0 wheels for upgrade checks.

## Plugin SDK compatibility

The core and its new tools require `maxitor-plugin-sdk>=2.1,<3`. Maxitor 4.22.0 keeps its existing range `>=1.11,<2`. Its installer and checks use the original SDK 1.x. Keep the format 2 reader in SDK 2.x. An SDK 1.x plugin runs with its own dependencies in the isolated plugin backend.

The core's `sdk` is the SDK major it uses itself. The required `plugin_sdk_majors` list declares which plugin SDK majors it accepts. Check membership in this list in addition to the following rules. The plugin's `sdk` remains a single major.

| Plugin passport | Plugin SDK | Event declarations |
| --- | --- | --- |
| 3 or 4 | 1.x or 2.x | No `events` section. Keep the original file rules and dependency checks. |
| 5 | 2.x | Require a compatible `events` extension for any `events` section, including `journal`. |

A supported major alone grants no access. Check `requires.maxitor`, file formats and dependencies as usual. Verify that the package's SDK requirement admits the declared major and that the isolated runtime uses that major. Reject conflicting evidence before serving traffic. SDK 1.x plugins retain ordinary operations and local logging. Report missing capture support separately from an empty list of offers.

## Passport examples

These fragments describe the two new plugin releases and one ordinary test subscriber. The real passports also include the ordinary application, frontend, storage, source and version fields. The source below is a package identifier for the example. The isolated stand resolves the exact local wheel and verifies its digest.

**Notes** retains `io.github.bystrovmaxim.notes`.

```yaml
passport: 5
name: notes
sdk: 2
dependencies:
  - extension: events
    version: ">=1.4,<2"
events:
  sends:
    - event: ItemAddedEvent
      channels: [business]
      levels: [info]
    - event: ItemRenamedEvent
      channels: [business]
      levels: [info]
  receives:
    - from: core
      events: [InvitationAcceptedEvent]
      channels: [business]
      levels: [info]
      receiver: /events/invitation-accepted
```

The [Notes catalog](../../../packages/maxitor-plugin-template/src/maxitor_notes/events.py) also contains six journal-only types covering draft changes, publication and rollback. `NoteEditedEvent` supplies `editor_id`, `editor_name`, `item_id`, `item_title` and `note_id`. The other five omit fields. The two offers above remain the full set available to an ordinary observer.

**Event Log** uses `io.github.bystrovmaxim.event-log`. Its local name is `event_log`. Request the [organization journal](organization-journal.md) alone. The installation plan requires separate approval and identifies this reviewed release by digest. The declaration alone conveys no access.

```yaml
passport: 5
name: event_log
sdk: 2
dependencies:
  - extension: events
    version: ">=1.4,<2"
events:
  journal:
    scope: organization
    receiver: /events/organization
```

**Notes observer** is a test fixture for ordinary subscriptions to a direct dependency. Its rights are confined to two public event types.

```yaml
passport: 5
name: notes_observer
sdk: 2
dependencies:
  - extension: events
    version: ">=1.0,<2"
  - id: io.github.bystrovmaxim.notes
    version: ">=1.0,<2"
    source: {pip: maxitor-plugin-template}
events:
  receives:
    - from: io.github.bystrovmaxim.notes
      events: [ItemAddedEvent]
      channels: [business]
      levels: [info]
      receiver: /events/item-added
    - from: io.github.bystrovmaxim.notes
      events: [ItemRenamedEvent]
      channels: [business]
      levels: [info]
      receiver: /events/item-renamed
```

## Core passport

The only supported core passport is format 2. The closed `maxitor-core.yaml` document requires `passport: 2`, `id: maxitor`, `reads`, `sdk`, `plugin_sdk_majors` and `events.sends`. Require a nonempty list of distinct positive integer plugin SDK majors including the core's own major. The core advertises plugin passport formats 3, 4 and 5. The reserved source `core` identifies `maxitor` in the dependency graph. The following declaration remains present with the extension disabled.

```yaml
passport: 2
id: maxitor
reads:
  plugin-passport: [3, 4, 5]
  plugin-schema: [1]
  navigation: [3, 4]
  foreign-keys: [1]
sdk: 2
plugin_sdk_majors: [1, 2]
events:
  sends:
    - event: InvitationAcceptedEvent
      channels: [business]
      levels: [info]
      organization_field: organization_id
```

Only a core event outside an organization address may use `organization_field`. It must name an actual organization field. A normal sign-in cannot be selected. Read plugin passports 3 and 4 unchanged and reject an `events` section in either. Require the format 5 reader for a plugin passport in format 5.

Use one strict SDK 2.x contract for the installed distribution, an explicit `--core-wheel`, catalog entries, the pinned setup wheel and activation. `GET /api/v1/core/passport` returns the file's fields plus the package version. `CorePassport.of` must validate the format and preserve the declared offers. Compare `events.sends` with the typed graph evidence for the selected release before admission.

Reject core format 1, unknown or missing formats and malformed declarations. Report the selected release, the offending field and the expected format. A format error on either author command exits 1. Never retry against another build or treat a rejected passport as an empty event list. An upgrade can start from a format 1 installation using its original tools. The new tools review the replacement package with format 2 before provisioning. A failed review leaves the running release and its data intact.

## Evidence from the graph

1. Walk the loaded service modules in deterministic order in a fresh exporter process, including actions outside public routes. Preserve the combined Maxitor web/core export and keep installer, runner, each plugin and the extension separate. Derive wire schemas from the loaded event and action types and actual adapter registrations. Use canonical writer-qualified public names. Reject ambiguous short names in one writer.
2. Add `packages/open-gnomon-protocol/graph/2.1.json` and its identical bundled graph-builder schema. Preserve every earlier file. Extend the closed vocabulary with typed event contract metadata, an external `EventReference` vertex and a non-DAG `subscribes` association from the subscriber's receiver action to the writer-qualified reference. Keep local `Event`, `field`, `domain_event` and `@emits` links. Include wire field types, requiredness, constraints, offered channel/level combinations and receiver envelope schema. Identify the release's typed organization events and capture support independently of public offers. Represent the protected journal scope with a dedicated reference and receiver edge. Resolve current writers in the preview without inventing dependency edges. References never import foreign actions, roles or resources.
3. A named subscription has a reference per event. For `any`, preserve the selector as a wildcard reference. Resolve it against the selected writer contracts to display every matching edge and the future-access warning in the installation graph. Keep the committed graph independent of the active registry. Test old and new graph validation, display, comparison, unchanged historical reads and deterministic re-export.
4. Package the exporter-generated event contract projection as `event-contract.json` inside the owning module of each event-aware wheel, including the core. The projection identifies producer, version, graph version, journal catalog, capture support, public events, typed payloads, receiver paths, actions, roles, envelope types, selectors and the digest of the canonical graph. Generate it from the same exporter invocation at build time and check equality with the committed graph projection in release tests. Only `./update-graphs.sh` writes tracked graphs.
5. At review, read the passport and, for an event-aware release, one bounded contract member from the digest-verified wheel without extracting or importing it. An unchanged SDK 1.x plugin in format 3 or 4 can lack `event-contract.json`. Record no capture support in that case. Reject duplicate, invalid, inconsistent or missing required metadata. A declared graph is a claim about code. Compare the actual isolated application's loaded routes and types with that claim before admitting traffic. Deny mismatches without invoking a receiver. The publisher's Python packaging dependencies must never install a plugin dependency.

## Compatibility decisions

Extend `maxitor_plugin_sdk.compat` with immutable version inputs. Author check, release review, preview, installer, core updates and activation use the same decision and stable error locations. Keep the [target selection and version checks](../../090-core-extensions/contracts/files.md#target-core-for-author-checks) from #127. The [format 2 requirement](#core-passport) supersedes its acceptance of earlier core passports. Add repeatable `--event-catalog <path>` to the author check for offline release inventories. A catalog identifies the complete reviewed set of available core and direct-writer releases by identity, version, wheel location and digest, plus active and selected extension versions. The installer reads equivalent version data from its registry.

- Require a compatible extension whenever `events` is present. Reject absent writers, transitive edges, undeclared events, empty filters, missing receivers, unknown routes, wrong roles and incompatible inputs. Report the subscriber, source, version, offending field and reason. Preserve the prior installation.
- Reserve `events.journal` for the reviewed Event Log distribution and installation. Verify `scope: organization`, the exact route, `JournalEvent` contract and delivery role. Reject combined `receives`, `from: any`, duplicate receivers and unapproved replacements. No ordinary writer dependencies are required. Detect missing capture support independently.
- Check every known release in each allowed range, including its endpoints where published. A missing contract for a named requirement or no known writer in range is a refusal. Re-evaluate dependents as releases enter the inventory and at activation. No claim about an unpublished future release is possible. A different wheel at the same version cannot silently replace reviewed evidence.
- A send declaration contains explicit, nonempty channel and level lists. Match permitted tuples per declaration. Never combine unrelated sends to create extra permissions. Incoming names, channels and levels are individually nonempty lists or `any`. Require the named combinations in each writer contract. A wildcard dimension imposes no specific value and can gain or lose matches. It includes security and debug when allowed. Show exact filters, current matches by source and future access before approval.
- A named receiver takes `ReceivedEvent[E]` for every event selected. The subscriber can generate local immutable wire types from the public contract. It never imports the source plugin. An event-name wildcard takes `ReceivedAnyEvent`. A shared action must accept the union of all its declared envelopes. Two subscriptions for one writer overlap if their name, channel and level sets all intersect, treating `any` as including future additions. Reject distinct receivers on overlap in either input order. Collapse matches for one compatible receiver before allocating a position.
- Choose the input type across the matching subscriptions before projecting any fields. If any of them selects `events: any`, use `ReceivedAnyEvent` with the complete validated public payload. Otherwise use `ReceivedEvent[E]` and the supported typed fields. Ignore declarations that miss the channel or level. `channels: any` and `levels: any` do not change the input type. Use the same rule in either declaration order, even when both input models accept the exact same fields.
- Removing an offered event, field, channel or level, changing a field type or making an optional field mandatory requires a major release. Adding an event, optional field, channel or level is compatible. Use an explicit compatibility projection for supported field additions. Validate the full source payload before selecting the fields supported by an older typed receiver. Preserve the original payload for wildcard receivers and never relax an action's closed input model.
- At handover, verify the old writer's [outgoing confirmations](delivery.md#upgrading-a-writer) and recheck the subscriber's [pending deliveries](../data-model.md#changing-the-active-version). An offline declaration review cannot decide either condition.
