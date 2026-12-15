# maxitor-plugin-sdk

File formats and compatibility checks for Maxitor, plugins and core extensions.

| Module | What it holds |
|---|---|
| `maxitor_plugin_sdk.schemas` | The JSON schemas of a plugin's files: the passport `maxitor-plugin.yaml` (formats 3 and 4 carry frontend sources, and 4 adds core extension requirements), `navigation.yaml` (format 4: the tree and the way each node opens; format 2 and a node declaring `history`, `room` or `controls` are refused by name, and so is a node with children and no `opens`, or a node without children that says it, the node named) and `foreign-keys.yaml`; the history a page's actions answer the time scale, `history-2.schema.json` (format 2: milestones of the kinds a page declares, a card of blocks). |
| `maxitor_plugin_sdk.extensions` | The [extension passport schema](src/maxitor_plugin_sdk/schemas/extension-passport-1.schema.json), wheel inspection and checks of socket requests against the selected core. |
| `maxitor_plugin_sdk.core_target` | Selects the installed Maxitor distribution or an explicit local wheel and reads its version, passport and optional socket catalog. |
| `maxitor_plugin_sdk.events` | Export and compare typed event contracts from [graph 2.1](../open-gnomon-protocol/README.md). |
| `maxitor_plugin_sdk.checks` | One plugin's files against their schemas, and the rules across fields a schema cannot express. |
| `maxitor_plugin_sdk.compat` | Compatibility of plugins with the core, other plugins and extension releases. |
| `maxitor_plugin_sdk.follow_guard.FollowGuard` | After checking the signed token and its route organization, call `await guard.refusal(bearer, organization)` before a user mutation. Construct the guard with the trusted core JWKS URL and the plugin audience. A return value of `None` admits the tab to the action’s ordinary access checks. |
| `maxitor_plugin_sdk.roles` | The core's roles a plugin's actions check: `MemberRole`, `AdministratorRole`, `ServiceRole`, and `CORE_ROLES` for a token coordinator's registry. A plugin declares no roles of its own; the check refuses a passport with `roles` and a node asking for anything but `member` or `administrator`. |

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
maxitor extension check probe.whl --core 4.22.0 --core-wheel test-core.whl
```

The SDK reads `maxitor-extension.yaml` from the package that owns the `maxitor.extensions` entry. For a socket named `probe-read`, `[version]` requests the version read and `{}` requests only the connection. Both require the core to list the extension as a consumer. The standard catalog has no sockets.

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

Use `maxitor[plugins]` for a compatibility decision in addition to file validation. From the repository root, with Maxitor 4.22.0 installed and the [test targets](../../docs/how-to/run-the-core-locally.md#run-a-core-extension) in `$RUN_DIR`, try the format 3 template.

```bash
PROJECT=packages/maxitor-plugin-template
maxitor plugin check "$PROJECT" --core 4.22.0
maxitor plugin check "$PROJECT" --core 4.21.1 \
  --core-wheel "$RUN_DIR/targets/maxitor-4.21.1-py3-none-any.whl"
```

The answers are `the plugin fits maxitor 4.22.0` and `the plugin fits maxitor 4.21.1`. Both plugin and extension checks require a wheel for any other version. Omitting it for 4.21.1 exits 2 and names the installed version. Passing a missing file or the 4.7.0 wheel exits 1. The latter reports `requested maxitor 4.21.1, found 4.7.0`. The SDK never substitutes the installed build for a bad target. `maxitor plugin build` still uses the installed core.

## Declaring extension requirements

Passport format 4 adds an entry with exactly `extension` and `version` under
`dependencies`. Ordinary plugin entries still require `id`, `version` and
`source`. A target may appear once per kind. Format 3 keeps its existing shape.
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

core = select_core("4.22.0").passport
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
| `sdk_major` | The plugin is built with another major version of this SDK than the core. |
| `dependency` | A plugin needs another that is missing or of a version outside its range; after an upgrade or a removal the refusal also names the change. |

A core describes itself with its passport, `GET /api/v1/core/passport`; a plugin with `maxitor-plugin.yaml`. `maxitor plugin check <path> --core <version>` puts both together.
