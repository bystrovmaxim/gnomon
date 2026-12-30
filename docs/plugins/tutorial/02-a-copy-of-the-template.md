# 2. A copy of the template

**Builds on**: [1. What you will build](01-what-you-will-build.md). **Next**: [3. Your tables](03-your-tables.md).

## Copy and rename

```bash
cp -R packages/maxitor-plugin-template ../acme-notes
```

Then choose three names, once and for good:

- **`id`** — the global identifier in reverse domain notation, `io.github.acme.notes`; it never changes, and a token for your plugin carries it in `aud`;
- **`name`** — the name in one Maxitor installation, `notes`: each version's schema `notes_<x>_<y>_<z>`, its database user `plg_notes_<x>_<y>_<z>`, its addresses `/p/notes/...`;
- **the package** — the Python package's name in `pyproject.toml` and the folder under `src/`.

Outside this repository the copy takes AOA and the SDK from PyPI: drop the `[tool.uv.sources]` table of its `pyproject.toml`.

## The passport

The passport `maxitor-plugin.yaml` is what Maxitor's installer reads from the wheel before it installs anything:

<!-- quote: packages/maxitor-plugin-template/src/maxitor_notes/maxitor-plugin.yaml -->
```yaml
passport: 7

# The global identifier: reverse domain notation, never changes.
id: io.github.bystrovmaxim.notes
# The name in one Maxitor installation: each version's schema notes_<version>, its user plg_notes_<version>, the path /p/notes.
name: notes
title: Notes
description: >
  Notes on the plugin's own items: who wrote what, and how it read at any past moment.
# Strictly x.y.z, equal to the version in pyproject.toml.
version: 0.23.1
# The major version of maxitor-plugin-sdk used inside the plugin backend. The core lists supported plugin majors.
sdk: 2

requires:
  maxitor: ">=4.28,<5"
  node: ">=22"

dependencies:
  - extension: events
    version: ">=1.4,<2"
references:
  version: 1
  targets: [note]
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

<!-- quote: packages/maxitor-plugin-template/src/maxitor_notes/maxitor-plugin.yaml -->
```yaml
backend:
  app: maxitor_notes.app:create_app

frontend:
  # The frontend's sources in the wheel: package.json, package-lock.json and the pages. Maxitor builds them with its
  # own @maxitor/panel; the wheel carries no built site.
  source: maxitor_notes/web
  navigation: maxitor_notes/navigation.yaml

# The plugin carries no SQL and no migrations: it declares its tables, and Maxitor builds them.
database:
  schema: maxitor_notes/schema.yaml
  foreign_keys: maxitor_notes/foreign-keys.yaml
```

- `version` equals the version in `pyproject.toml`, strictly `x.y.z`;
- `requires.maxitor` is the range of core versions your plugin works with;
- `backend.app` is the factory Maxitor's runner starts; `frontend.source` is where the frontend's sources travel inside the wheel: the installer builds them with the core's own `@maxitor/panel` before it deploys the version;
- there is no `roles` section: a plugin works with the core's roles (chapter 6).

Use the highest minimum version required by any API in your plugin. The optional page pills in [chapter 8](08-the-page.md#create-page-pills-through-the-core-api) need Maxitor 4.12.1, which supplies panel 0.8.0. Notes 0.23.1 requires Maxitor `>=4.28,<5` and `maxitor-plugin-sdk>=2.5,<3` so each write can check the original installation while holding the organization lock. Keep those bounds. Changing only the frontend's panel dependency leaves the installer's core unchanged. See [compatibility](../compatibility.md).

Keep the two entry point names in `pyproject.toml` aligned with the passport's `name`. The first identifies the module containing the passport. The second declares that the reviewed release protects its writes, including event receipts. The installer reads these declarations from the wheel.

<!-- quote: packages/maxitor-plugin-template/pyproject.toml -->
```toml
[project.entry-points."maxitor.plugins"]
notes = "maxitor_notes"

[project.entry-points."maxitor.installation_writes"]
notes = "maxitor_plugin_sdk.check_installation_write_action:CheckInstallationWriteAction"
```

The declaration alone cannot protect a write. Follow [chapter 5](05-writing.md) for user changes and [chapter 17](17-depending-on-another-plugin.md#receive-a-change) for deliveries. Review every write path before declaring support. A release without the declaration can block removal even after an upgrade.

The `references` block makes a published note available as a protected target. A consumer can ask Notes to keep it available. An attempt to publish its removal or roll back to a revision without it then fails until the link is released. Draft text stays editable. When copying the template, follow [the owner guide](../protected-references.md) to adapt the target and its publication guard together. A plugin with no protected targets or uses can omit this block and the matching SDK bindings.

When copying the template, review each event. Even an event omitted from `sends` can give the approved journal all its fields. Keep the two public offers only if your plugin emits those typed events. Keep the receiver and its counter only if your plugin acts on accepted invitations. Remove unused declarations, registrations and schema entries together. Rebuild the graph and wheel after changing the contract. See [recording and receiving events](../../extensions/events/index.md).

## Check it

```bash
uv run maxitor-plugin-check packages/maxitor-plugin-template
```

It prints nothing and exits with 0. A passport that declares roles is refused:

```text
passport: a plugin declares no roles of its own; its actions check the core's member, administrator or service
```

Check the project against the installed core.

```bash
uv run --all-extras maxitor plugin check packages/maxitor-plugin-template --core 4.29.0 --extension events=1.4.0
```

```text
the plugin fits maxitor 4.29.0
```

To try another core offline, use a local Maxitor 4.21.1 wheel. This example uses the [stand's historical target](../../how-to/run-the-core-locally.md#run-a-core-extension). Run the commands at the repository root with `RUN_DIR` set to that stand. You may substitute a real release wheel.

```bash
OLD="$RUN_DIR/targets/maxitor-4.21.1-py3-none-any.whl"
uv run --all-extras maxitor plugin check packages/maxitor-plugin-template \
  --core 4.21.1 --core-wheel "$OLD"
```

Expect exit 1 with `passport must be format 2`. SDK 2 checks the supplied core before comparing the plugin files. Notes uses plugin format 7 with SDK 2.5 or later in the 2.x series. A plugin that needs a core extension can use [format 4](../compatibility.md#requiring-a-core-extension). Use [format 5](../../../packages/maxitor-plugin-sdk/README.md#checking-event-subscriptions) to offer or subscribe to events.

| Change to the second command | Expected result |
| --- | --- |
| Omit `--core-wheel "$OLD"` | Exit 2. The check names requested 4.21.1 and installed 4.29.0 and asks for the option. |
| Pass a nonexistent path | Exit 1 with `cannot read core wheel`. |
| Pass `$RUN_DIR/targets/maxitor-4.7.0-py3-none-any.whl` | Exit 1 with `requested maxitor 4.21.1, found 4.7.0`. |

`--core-wheel` applies to review. Use the **installed** core for the frontend build.

## Build the frontend as Maxitor will

Your wheel carries `web/` as sources; Maxitor's installer builds them with the core's own `@maxitor/panel`, whatever version your `package.json` names, and installs only what the core's npm list allows. Run the same step yourself, with Docker running and the core you target installed:

```bash
uv run --all-extras maxitor plugin build packages/maxitor-plugin-template --core 4.29.0
```

```text
maxitor-plugin/notes_0_23_1-frontend:<source-hash>-4.29.0
```

A page that does not compile ends the build with exit 1 and the line the installer would record:

```text
app/[org]/page.tsx(12,7): error TS2322: Type 'number' is not assignable to type 'string'.
```

Keep `package-lock.json` beside `package.json`: the build installs strictly by it and refuses a lock that does not match.

## Keep the earlier plugin working

The current template needs the [events extension](../../extensions/events/setup.md). A plain core can still run the original Notes 0.18.0 with its SDK 1.11.0 runtime. It has no event capture. The isolated admission exercise installs the original wheel, creates Payments and renames it to Billing. For a new event-aware release, update the core tools first. Move the plugin to passport 5 and SDK 2.1, declare the extension, rebuild the graph and wheel, then check the installed recipients before changing the active version. Keep the old wheel and data available through the transfer. See [compatibility](../compatibility.md).
