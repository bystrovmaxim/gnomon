# Compatibility and plugin admission

[Plan](../plan.md) · [Stored requirements](../data-model.md) · [Concurrency](deployment.md)

## Passport format 4

Dispatch on the declared passport number in both project and wheel checks. Preserve format 3, including mandatory sources for plugin dependencies. Continue the named refusals for formats 1 and 2. Advertise `reads.plugin-passport: [3, 4]` in `maxitor-core.yaml` and the existing core passport response. Preserve its other fields. A target that reads only 3 must reject 4.

For `maxitor plugin check`, pass the [selected build's passport](files.md#target-core-for-author-checks) to `decide`. Use its version for the core range, its `reads` for every plugin file and its `sdk` for the major check. A format 4 plugin must receive a format refusal against 4.21.1 even when the local core reads format 4 and the supplied inventory meets every extension requirement. A core wheel from before #127 needs no socket catalog for this check.

Format 4 retains the existing top-level contract. Its dependency list accepts two closed, disjoint shapes. The following fragment exercises both.

```yaml
passport: 4
dependencies:
  - id: io.github.acme.tags
    version: ">=1.0,<2"
    source:
      pip: acme-maxitor-tags
  - extension: probe
    version: ">=1.0,<2"
```

An extension edge contains exactly `extension` and `version`. Reject empty or invalid ranges, both identifiers together, repeated targets of one kind, an extension with a `source`, an ordinary plugin without a source, and unknown fields. Validate extension keys with the [passport rules](files.md). Preserve the plugin-only checks on navigation, backend, sources and declared tables.

## SDK decision

- Add distinct immutable values for an extension release and an extension requirement. An installed release has an identifier and version. Its verified passport also supplies the core range when evaluating a proposed deployment. A requirement has a target key and range. Keep the existing plugin-only `dependencies` collection and add a default-empty `extension_requirements` collection.
- Extend `decide(core, plugins, *, extensions=())` and `decide_change(core, installed, change, *, extensions=())` without changing existing positional calls. Materialize each inventory once. Reject duplicate extension identities. Compare versions using the SDK's existing `_within` semantics. Only plugin-to-plugin edges participate in the current cycle, navigation, service-token and disable checks.
- Share the extension requirement decision with marketplace admission and setup. On mismatch emit a typed refusal with the requesting plugin and version, extension key, range and observed version or absence. The offline plugin check uses only the releases named by `--extension`, defaulting to an empty inventory. Installation uses the platform inventory. Setup checks each organization's installed versions against the candidate. Never flatten the organizations into one list of plugin versions.

| Required by the test plugin | Enabled inventory | SDK and installer outcome |
| --- | --- | --- |
| `probe >=1.0,<2` | Empty | `extension_missing` |
| Same | `probe 1.0.0` | Accept |
| Same | `probe 1.1.0` | Accept |
| Same | `probe 2.0.0` | `extension_range` |
| Same | A plugin called probe only | `extension_missing` |
| Format 3 Notes, no extension edge | Empty | Same result as before |

## Where to make the decision

| Stage | Contract |
| --- | --- |
| Marketplace wheel review | Validate structure and core support. Persist both kinds of edges separately in the version transaction. Missing extension availability is a property of the installation. It does not permanently reject a valid wheel. |
| List and details | In the existing organization plugin list and details, return `extension_requirements` separately from plugin dependencies. Each item has `extension`, `version`, nullable `installed_version` and `status` (one of `compatible`, `extension_missing` or `extension_range`). An empty list preserves the existing presentation. Show the requirement and precise reason in the existing Plugins UI. No extension install control. |
| Install, retry and enable | After authorization, check the exact version against the active and selected releases under the shared guard. Return HTTP 409 with `extension_missing` or `extension_range` before changing state on conflict. Accepted install and retry requests enter `installing`. |
| Final deployment | [Recheck the queued version](deployment.md#queued-installation-and-final-enablement) before provisioning or enabling. On conflict record `failed` with the extension, range and conflicting version or absence. Identify a pending release as selected. Show the reason only to the affected organization. |
| Extension setup or core activation | Use each organization's `plugin_version_id` for `enabled` and `disabled` rows only. Skip `installing`, `failed` and `removed`. Reject any incompatible installed version. Display all blockers only to the operator. Recheck before migrations. |

Keep the existing organization-scoped routes. Read `GET /api/v1/organizations/{code}/plugins` and its `/{passport_id}` details action. The write paths remain `POST /api/v1/plugins/install`, `/retry` and `/enable` under the same prefix. Authorize before returning any diagnostic. Legacy plugins return an empty requirements list.

The organization administrator must be able to distinguish “requires probe >=1.0,<2, missing” from “requires probe >=1.0,<2, installed 2.0.0”. Use the current error envelope and shared production components. A rejected request creates no queue entry. A rejected retry leaves the prior failure intact. No operation initiated by a plugin or organization administrator can modify the selected extension set.
