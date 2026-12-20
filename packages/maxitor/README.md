<p align="center">
  <img src="https://raw.githubusercontent.com/bystrovmaxim/aoa/main/docs/assets/aoa-logo.png" alt="AOA" width="540"><br><br>
  <a href="https://pypi.org/project/maxitor/"><img src="https://img.shields.io/pypi/v/maxitor?label=PyPI" alt="PyPI"></a>
  <a href="https://www.python.org/downloads/"><img src="https://img.shields.io/badge/python-3.12%2B-blue?logo=python&logoColor=white" alt="Python 3.12+"></a>
  <a href="https://github.com/bystrovmaxim/gnomon/blob/main/LICENSE"><img src="https://img.shields.io/badge/license-Apache_2.0-blue" alt="Apache-2.0"></a>
  <a href="https://github.com/bystrovmaxim/gnomon/blob/main/packages/open-gnomon-protocol/README.md"><img src="https://img.shields.io/badge/Open_Gnomon_Protocol-2.1-informational" alt="Open Gnomon Protocol 2.1"></a>
</p>

# maxitor

**Your system's model, built from its code: kept with every change, checked in CI, and drawn as live diagrams.**

Maxitor is one package with parts you choose at install time:

| Part | What it does | Install |
|---|---|---|
| **`graph-builder`** | Keeps each service's model graph in one file beside its code, by the [Open Gnomon Protocol](https://github.com/bystrovmaxim/gnomon/blob/main/packages/open-gnomon-protocol/README.md), and fails CI when a file is stale — every pull request shows what it did to the model | `pip install maxitor` |
| **the web part** | Maxitor's web part: the full graph, entity diagrams, use cases and lifecycles of an AOA service, live in the browser | `pip install "maxitor[web]"` |
| **`repo-graph-port`** | A service that reads each graph's history from its repository — every merged pull request that changed the graph file is a version, with its description and tags — and serves any version's graph; the only part that talks to GitHub | `pip install "maxitor[repo-graph-port]"` |
| **the core** | Maxitor's own core: sign-in by email and password or a provider the person's country allows, organizations and their frame, on its own PostgreSQL database ([its README](https://github.com/bystrovmaxim/gnomon/blob/main/packages/maxitor/maxitor-core/README.md)) | `pip install "maxitor[core]"` |
| **`maxitor setup --profile`** | Prepares a complete deployment of approved core extensions on the installer host | `pip install "maxitor[plugin-installer]"` |
| **`maxitor extension check`** | Reviews a local core extension wheel and its requested permissions against a specific Maxitor build | `pip install "maxitor[plugins]"` |
| **`maxitor plugin check`** | Checks a plugin against a version of the core, with [`maxitor-plugin-sdk`](https://github.com/bystrovmaxim/gnomon/blob/main/packages/maxitor-plugin-sdk/README.md) | `pip install "maxitor[plugins]"` |
| **`maxitor plugin build`** | Builds a plugin's frontend the way the core's installer builds it — the core's `@maxitor/panel`, its npm list, no network — and prints the image or the first error; needs Docker | `pip install "maxitor[plugins]"` |
| **skills** | `aoa-graph-builder-setup`, the skill a coding agent follows to connect a project | comes with every install |

`pip install "maxitor[all]"` includes the core and its SDK dependency. Use `pip install "maxitor[plugins]"` for the author commands alone. The base install brings only `jsonschema` and `jsonschema-rs` for graph checks. A command whose dependencies are missing names the extra to install.

## Checking an event contract

The web and core share one [graph](maxitor-web/graph.json). The installer and runner export their own graphs. Each exporter walks the service in a fresh process, including actions with no HTTP route. Run `graph-builder validate packages/maxitor/maxitor-web/graph.json` from the repository root to check the [2.1 format](../open-gnomon-protocol/README.md). The base installation can read this format without the plugin SDK.

The Maxitor wheel carries `maxitor/core/event-contract.json`. It identifies the release, the digest of the combined graph and which organization events have typed fields. The core offers `InvitationAcceptedEvent` on `business/info`. Recording requires the events extension. The [format 2 passport](maxitor-core/maxitor/core/maxitor-core.yaml) lists the SDK majors a plugin may use, even on installations without the events extension. The [SDK guide](../maxitor-plugin-sdk/README.md#comparing-event-contracts) explains how to compare releases.

## Organization events

Use the [operator guide](../../docs/extensions/events/setup.md) with Maxitor 4.27.0 and SDK 2.4.0. The ordinary core has three sockets reserved for `events`. The operator grants submission, inspection, reporting and skip on `events-accept`, two scoped reads on `core-reads` and delivery on `worker`. The worker runs separately after web activation. With no selected extension the core can continue serving plugins that require none. The previous 4.22.0 production catalog was empty. The test probe needs its own review build.

The [publisher and receiver guide](../../docs/extensions/events/plugins.md) follows an action from the logger to its PostgreSQL receipt. Review the [journal scope](../../docs/extensions/events/journal.md) before enabling it in an organization.

## Reviewing a core extension

Run `maxitor extension check probe.whl --core 4.27.0` to check a local wheel against the installed Maxitor 4.27.0. Add `--core-wheel test-core.whl` to select a particular build, even at the same version. Its own passport and socket catalog determine the result. If the installed version differs, supply a matching local wheel.

The check runs offline. It reads both packages without installing them or calling the extension. A successful review prints the distribution, extension ID, version, SHA-256, setting names with secret flags and each requested socket and right. The standard 4.27.0 build declares only [event intake](../../docs/extensions/events/index.md). A package requesting `probe-read.version` therefore needs a test build that offers that read.

### Using a private socket

An extension imports its types from `maxitor.core.extension_api`. Its entry point `bind(binding)` returns an asynchronous context manager. The binding provides the extension’s declared settings, its own optional resource operation and a read-only map of approved connections. A saved operation expires when that binding closes, including when the same extension reconnects.

On a test host that grants `probe-read.version`, `await binding.sockets["probe-read"].read_version()` returns only the running version. The call accepts no arguments. The stand admits only `probe`. In the two-consumer policy test a second identity has a connection without the right to read. The core creates a fresh internal context for each read. User and service tokens cannot grant that role, and the private action has no HTTP route.

## Preparing a deployment

After `maxitor-core migrate`, run `maxitor setup --profile /srv/maxitor/release.yaml`
on the installer host. The profile selects an exact core build, all its dependencies,
the extension wheels and the approvals for each extension. The installer verifies
the complete set before changing the selected release. It keeps the previous
environment available to running processes.

See [Preparing core extensions](tools/plugin-installer/README.md#preparing-core-extensions)
for the required accounts, files and recovery procedure. Setup ends at selection.
Starting the selected release, running its migrations and activating it belong to
the serving core.

## Starting a prepared release

On the serving host set `MAXITOR_EXTENSIONS_DIR` to the selection link and run
`maxitor-core serve`. The launcher starts the selected Python environment in
isolated mode. It checks the complete release before importing any extension.
The server becomes ready after all migrations and bindings succeed. The
[core guide](maxitor-core/README.md#starting-core-extensions) describes the
order, private resources and recovery after a failed start.

## Checking plugin requirements

Maxitor 4.27.0 supports [protected references](../../docs/plugins/protected-references.md) in plugin passport 7. A consumer can link a record to a published note. The SDK routes requests between plugins through the [core gateway](../../docs/plugins/core-api.md#protected-reference-requests), which checks the organization, caller and declared use. Notes checks each removal in its own database, including during rollback. Disabling the consumer keeps the protection in place. A member must still have current access to open either record.

Run `maxitor plugin check "$PROJECT" --core 4.27.0 --reference-owner "$OWNER_WHEEL"` to verify the target type and owner range. Without owner evidence the check reports an unchecked declaration. See the [verification guide](../../specs/095-protected-plugin-references/quickstart.md) for the three isolated author examples.

Maxitor 4.25.0 adds [plugin passport 6](../maxitor-plugin-sdk/README.md#checking-an-optional-plugin-dependency).
Use `maxitor plugin check ./my-plugin --core 4.27.0` to check a consumer with its optional providers absent.
The command still requires every mandatory provider. The core passport stays at format 2 and lists plugin formats 3–6.
When upgrading, run `maxitor-core migrate` to apply [migration 0013](maxitor-core/schema/plugins/README.md#optional-plugin-declarations).
The [Dashboard walkthrough](../../docs/plugins/tutorial/17-depending-on-another-plugin.md) shows how to keep an independent page, call another plugin and add a page under one of its items.

With Maxitor 4.27.0, a format 6 subscriber can name an explicitly declared optional provider before its wheel is available.
The [author check](../maxitor-plugin-sdk/README.md#checking-an-optional-event-source) reports `pending` for an absent
provider and compares each available release separately. The marketplace preserves the whole declaration.
Checking a release neither installs the provider nor authorizes delivery.

A plugin can require a core extension with a version range in passport format 4.
Format 3 still works. In **Settings → Plugins**, open **Details** to see the
active release or learn which requirement is missing. Only a platform
administrator can change the extension set through setup.

Check a local project against the installed Maxitor build with a simulated
inventory. The example assumes a project that needs `probe >=1.0,<2`.

```bash
maxitor plugin check ./my-plugin --core 4.27.0 --extension probe=1.1.0
```

Repeat `--extension` for each available release. To check a different Maxitor
version, also supply its local wheel with `--core-wheel`. The
[compatibility guide](../../docs/plugins/compatibility.md#requiring-a-core-extension)
covers the passport, older builds and refusals.

### Check the same project against two releases

The [local extension stand](../../docs/how-to/run-the-core-locally.md#run-a-core-extension) supplies historical test wheels. From the repository root with Maxitor 4.27.0 installed, compare the unchanged Notes template.

```bash
PROJECT=packages/maxitor-plugin-template
maxitor plugin check "$PROJECT" --core 4.27.0
maxitor plugin check "$PROJECT" --core 4.21.1 \
  --core-wheel "$RUN_DIR/targets/maxitor-4.21.1-py3-none-any.whl"
```

The first command prints `the plugin fits maxitor 4.27.0`. The historical target exits 1 with `passport must be format 2`. Both author checks use an explicit wheel even at the installed version. A different version without its wheel exits 2. Keep the original tools with a format 1 installation until you review its replacement. `maxitor plugin build` uses the installed core.

A plugin in format 5 may declare event offers and receivers. The [offline catalog example](../maxitor-plugin-sdk/README.md#checking-event-subscriptions) includes the direct writers and the planned extension release. The installer saves the reviewed contracts with each version. An organization must approve any request for the common journal separately.

To try the private read from an empty project, follow [Writing an extension](../../docs/extensions/tutorial/index.md).

## Get started

### The fastest way: one prompt to your coding agent

```text
Install and run this skill for the current project:
https://raw.githubusercontent.com/bystrovmaxim/gnomon/main/packages/maxitor/skills/aoa-graph-builder-setup/SKILL.md

Walk me through the wizard in my language. Ask one question at a time and wait for my answer. For each decision, explain in plain words: what you found, what you propose to change, why you recommend this option, and what happens if I choose another. Explain each technical term the first time you use it.

First check whether the current project fits. If it is empty or has no source of graphs, explain the situation and stop without creating any configuration or checks. If some services are already connected, keep the settings that work, and discuss the new services one at a time.

If I do not understand a question, give a concrete example and come back to the same decision. Before applying anything, show the summary: my decisions, which files will change, and what will remain to do by hand. Apply changes only after I confirm. Do not create commits or pull requests.
```

The agent follows a four-stage wizard in your language: discover the project, settle each service's choices, choose updating and checking, then review the proposed changes. Each question explains one decision, a recommendation and the consequences of the alternatives. You can ask for an example, go back, change an answer or pause. Nothing is applied to the target project until the proposed changes are reviewed and authorized. Asking to review or edit the skill itself does not start setup.

The wizard proves exports in a temporary folder, then applies the accepted exporters, graph files and integrations. A deferred optional integration remains explicitly manual; mandatory release versioning cannot be deferred. It leaves the result for you to review and commit; serving graph history from the main branch requires those files to reach that branch.

Already have the package? `graph-builder skill > .claude/skills/aoa-graph-builder-setup/SKILL.md` (or `.cursor/skills/…`), then ask the agent to *run aoa-graph-builder-setup*. Run it again any time: on a configured project it is an audit.

### What the wizard asks you to decide

The wizard sets up two independent parts, version checks and saved graphs; you may choose either, both or neither. Every run audits the project and proposes only the difference. Version decisions stay in `[setup]` of the root `version.toml`, graph decisions in `[setup]` of `graph-builder.toml`. It never raises a version number for you, and release tags stay optional. See [the setup guide](../../docs/how-to/graph-setup.md).

It finishes one service before moving to the next. First decide whether to connect a newly discovered service (including its exporter if needed), then where to save its map if that is not already established. After the services, choose how to refresh their maps and how to detect a forgotten refresh. Existing working arrangements are retained, not turned into repeat questions. Technical commands and proof accompany the final review rather than crowding each question.

An illustrative question, with fictional project paths:

> **2/4 · Services · game-back — save a map of this service?**
>
> `game-back` contains the game's model, but no command saves its map. A small exporter has been proven in a temporary folder. Connecting it lets you review model changes alongside code changes.
>
> 1. **Connect it (recommended):** add `packages/game-back/game_back/build_graph.py`, the program that produces the map. You will review the saved map when the model changes; its location comes next.
> 2. **Leave it out for now:** add nothing for this service; this setup will not track its model changes.

If you answer “leave it out”, the wizard acknowledges that consequence and skips that service's file-location question. If you answer “I do not understand”, it explains a concrete case: “Adding an entity changes the model. The saved map lets the same code review show that new entity. Leaving this service out means this setup will not save that map.” It then returns to the same decision, without treating the explanation request as acceptance. This is an illustrative dialogue, not a recorded agent run.

| Case | What the wizard does |
|---|---|
| New service with an export command | Proves the command; settles inclusion and any unresolved file location |
| Model with no export command | Proves a small exporter; explains its addition as part of connecting this service |
| No graph producer | Explains the prerequisite and leaves the service out; never invents a graph |
| Current configured graph | Preserves its destination and working integrations |
| Missing saved graph | Writes it when applying the accepted setup; no redundant missing-file question |
| Stale saved graph | Explains that it describes the old model; offers proven refresh or explicit exclusion from checks |
| Broken build or refused graph format | Shows the cause and a proven correction, or a blocker; exclusion leaves the old file untouched |
| Invalid configuration | Treats it as a configuration problem and prepares a repair before dependent decisions |
| No local check run | Explains an explicit update command/target versus manual refresh; does not invent a full test pipeline |
| Update only after a dependency update | Explains that service-code changes still require a refresh; asks about the extra integration separately |
| Missing CI | Offers a check for the actual hosting provider or deferral; deferral leaves checks manual |
| No included services | Creates no empty config and asks no irrelevant integration questions |
| Fully healthy audit | All mandatory items, including version tags and enforcing CI, are done; reports evidence without a redundant question |
| “Details” or “show my choices” | Shows the requested information while retaining the current unanswered decision |
| “Back” or a changed answer | Revisits that decision and removes invalid dependent choices; retains unrelated answers |
| Ambiguous answer, silence or “I do not understand” | Keeps the choice pending; clarifies or explains |
| “Do what is best” | Accepts the current recommendation, unless broader delegation is explicitly stated |
| Pause or stop before applying | Pause keeps a resumable summary; stop discards temporary drafts; neither changes project files |
| Apply fails or scope changes | Reports partial changes and exact failure, or returns to the changed decision; does not claim success or erase user work |

Updating and checking are different: `graph-builder write` refreshes files; `graph-builder check` detects stale files without rewriting them. A failing CI check blocks merging only when repository rules require it. The wizard does not change those rules. A local update step runs only after the other checks pass.

Before applying, you see the before/after table, affected files, prepared changes, commands, proof and any manual work left. You can apply, revise a choice or stop. The skill remains a single file, so `graph-builder skill` delivers the whole wizard. A live conversation is still needed to judge how clearly a particular agent follows these instructions; package tests alone do not establish that.

### By hand, in four steps

**1. Export each service's model** — a command, in any language, that prints the service's graph by the [protocol's schema](https://github.com/bystrovmaxim/gnomon/blob/main/packages/open-gnomon-protocol/README.md) and nothing else. Only the project knows its model, so the project writes this command; `graph-builder` runs it, checks what it prints, and keeps the file.

An AOA service (Python) — the framework builds the graph:

```python
# Fragment: `my_service` stands for a module of your own.
# my_service/build_graph.py
import importlib
import sys

from aoa.action_machine.graph.node_graph_coordinator_factory import create_node_graph_coordinator


def main() -> None:
    importlib.import_module("my_service.app")  # registers the service's actions, entities and resources
    sys.stdout.write(create_node_graph_coordinator().to_json())


if __name__ == "__main__":
    main()
```

A Node service — the project's own code describes its model:

```js
// scripts/export-graph.mjs
import { buildModelGraph } from "../src/model/graph.js";
process.stdout.write(JSON.stringify(buildModelGraph()));
```

Any other stack works the same way: a Java task, a 1C export, or `cat build/graph.json` when another step already wrote the file.

**2. List the graphs** in `graph-builder.toml` at the repository root:

```toml
graph_builder = "1.0"

[[graph]]
name  = "my-service"
build = "uv run python -m my_service.build_graph"    # or: node scripts/export-graph.mjs
file  = "my_service/graph.json"
```

**3. Write them** — `graph-builder write` — and commit `graph-builder.toml` with the graph files. Without installing anything but [uv](https://docs.astral.sh/uv/): `uvx --from maxitor graph-builder write` (uv fetches its own Python; the project needs none).

**4. Check them in CI**: prepare the project's environment the way its other jobs do, then one step:

```yaml
- uses: actions/checkout@v4
- uses: actions/setup-node@v4          # or setup-java, or setup-uv + uv sync — whatever the builds need
- run: npm ci
- uses: bystrovmaxim/gnomon/packages/maxitor/tools/graph-builder@maxitor-v3.15.0
```

The step runs `graph-builder check`: every build again, every graph checked against the protocol's schema, every file compared with what its build prints.

From then on, a pull request that changes the model without its graph file fails, naming each difference by id — and `graph-builder write` with one more commit fixes it.

### See the system

```bash
pip install "maxitor[web]"
maxitor
```

Open `http://127.0.0.1:8000` and point it at an AOA service's graph.

## Learn more

- **[The `graph-builder` command](https://github.com/bystrovmaxim/gnomon/blob/main/packages/maxitor/tools/graph-builder/README.md)** — commands, configuration, how graphs are kept in a repository, the CI check, use from Python
- **[The web part](https://github.com/bystrovmaxim/gnomon/blob/main/packages/maxitor/maxitor-web/README.md)** — the diagrams, the API, running it, its architecture
- **[`repo-graph-port`](https://github.com/bystrovmaxim/gnomon/blob/main/packages/maxitor/tools/repo-graph-port/README.md)** — a graph's history from its repository: versions, keys, public links, webhooks
- **[aoa-graph-builder-setup](https://github.com/bystrovmaxim/gnomon/blob/main/packages/maxitor/skills/aoa-graph-builder-setup/SKILL.md)** — the skill an agent follows
- **[Open Gnomon Protocol](https://github.com/bystrovmaxim/gnomon/blob/main/packages/open-gnomon-protocol/README.md)** — the graph's language, which any language can follow
- [Changelog](https://github.com/bystrovmaxim/gnomon/blob/main/packages/maxitor/CHANGELOG.md) · [Source](https://github.com/bystrovmaxim/gnomon/tree/main/packages/maxitor) · [Issues](https://github.com/bystrovmaxim/gnomon/issues)

`maxitor` 3.0.0 replaces two earlier packages, the app's and the command's; [the changelog](https://github.com/bystrovmaxim/gnomon/blob/main/packages/maxitor/CHANGELOG.md) says what to change in an install or an import.

Apache License 2.0.
