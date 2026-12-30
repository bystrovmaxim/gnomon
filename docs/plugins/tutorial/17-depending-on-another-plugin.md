# 17. Depending on another plugin

[Tests](13-tests.md) · [Tutorial index](index.md) · [Core API](../core-api.md#discover-a-connection) · [Responsibilities](../responsibilities.md#connecting-two-plugins)

Imagine a dashboard with an independent overview. If an organization also uses Notes, its members should see a Dashboard page under each item they can read. A member opens the page and sees the item's current title. The Notes author has nothing to release.

| What your plugin needs | What to declare |
| --- | --- |
| It cannot work without the provider | [A required dependency](#keep-the-provider-required) |
| It can work alone and call the provider when available | [An optional dependency](#make-the-provider-optional) and [API-only navigation](#use-the-api-alone) |
| It can work alone and receive changes while connected | [An optional subscription](#subscribe-to-an-optional-provider) and the events extension |
| Its records must prevent deletion of a provider object | A direct dependency and a [protected reference](../protected-references.md) |
| It also has a page for a provider item | The same optional dependency and [one attachment](#attach-a-page) |

## Check the packages

Use Python 3.12 and uv. In a checkout with the pinned AOA submodule, run `uv sync --frozen --all-extras --all-packages` and `export GNOMON="$PWD"`. In the same shell, change to a fresh practice directory outside the checkout. Put the Maxitor 4.28.0 wheel, SDK 2.5.0 wheel, Dashboard 1.0.0 wheel and Dashboard source archive in `kit/`. Supply the compatible AOA wheels there if your index lacks them. The example uses `aoa-action-machine` 1.6.0b2 and `aoa-fastapi-adapter` 1.5.0. The [maintainer procedure](../../../specs/093-optional-plugin-dependencies/quickstart.md#reproduce-the-author-guide) builds these files locally. Use only its first preparation block and return here for the current versions.

```bash
uv venv --python 3.12
source .venv/bin/activate
uv pip install --find-links kit 'kit/maxitor-4.28.0-py3-none-any.whl[plugins]' \
  kit/maxitor_plugin_sdk-2.5.0-py3-none-any.whl kit/maxitor_plugin_dashboard-1.0.0-py3-none-any.whl
tar -xzf kit/maxitor_plugin_dashboard-1.0.0.tar.gz
project=maxitor_plugin_dashboard-1.0.0
maxitor plugin check "$project" --core 4.28.0
```

Expect `the plugin fits maxitor 4.28.0`. This command reads a source directory. To check the installed versions and the actual wheel, use the SDK's wheel reader. The consumer includes an event contract even though it has no subscriptions.

```bash
python - <<'PY'
from importlib.metadata import version
from importlib.util import find_spec
from zipfile import ZipFile
from maxitor_plugin_sdk.events.catalog import review_wheel

assert find_spec("maxitor_notes") is None
for dist in ("maxitor", "maxitor-plugin-sdk", "maxitor-plugin-dashboard"):
    print(dist, version(dist))
with ZipFile("kit/maxitor_plugin_dashboard-1.0.0-py3-none-any.whl") as archive:
    release = review_wheel(archive, "maxitor_dashboard/maxitor-plugin.yaml")
    assert release.contract is not None
    assert "maxitor-plugin-template" not in release.packages
    print(release.passport["dependencies"])
PY
```

The three versions should be 4.28.0, 2.5.0 and 1.0.0. The printed declaration names Notes. The wheel check validates the packaged passport, dependency metadata and event evidence. The installer still checks navigation and the organization's live selection.

## Keep the provider required

Suppose the product has no independent overview. Keep the provider required. Save this fragment as `required.yaml` beside `kit/`. It replaces only the dependency list in a practice copy of Dashboard.

<!-- example: required -->
```yaml
dependencies:
  - id: io.github.bystrovmaxim.notes
    version: ">=0.21,<1"
    source: {pip: maxitor-plugin-template}
```

```bash
cp -R "$project" required
python - <<'PY'
from pathlib import Path
import yaml

path = Path("required/src/maxitor_dashboard/maxitor-plugin.yaml")
doc = yaml.safe_load(path.read_text())
doc.update(yaml.safe_load(Path("required.yaml").read_text()))
path.write_text(yaml.safe_dump(doc, sort_keys=False))
PY
result=0
maxitor plugin check required --core 4.28.0 || result=$?
test "$result" = 1
```

The checker should exit 1 with `dependency` and `io.github.bystrovmaxim.notes is not installed`. Providing the source locator alone does not select a release. An enabled required consumer prevents disabling the provider. A required provider must be enabled before the consumer can run. You can retain an existing supported passport. In formats 6 and 7, explicit `optional: false` also keeps this behavior.

## Make the provider optional

Return to the unmodified `$project`. In your own consumer, keep the ID and range. Dashboard uses `passport: 6`, `sdk: 2`, `requires.maxitor: ">=4.25,<5"` and the Python requirement `maxitor-plugin-sdk>=2.2,<3`. The [version table](../compatibility.md#optional-plugin-dependencies) explains which cores can read the result. Replace the required entry with the one Dashboard ships.

<!-- quote: packages/maxitor-plugin-dashboard/src/maxitor_dashboard/maxitor-plugin.yaml -->
```yaml
dependencies:
  - id: io.github.bystrovmaxim.notes
    name: notes
    optional: true
    version: ">=0.21,<1"
```

Use the provider's declared name. The ID identifies the package, the short name identifies the route and tree namespace, and the pip name identifies a Python distribution. Never derive one from another. A valid `source` is optional metadata here. Maxitor never downloads, enables or keeps a provider enabled through this entry.

Keep plugin distributions out of `project.dependencies`. Source and wheel checks recognize `source.pip` and explicitly supplied wheels. Offline checks cannot identify an arbitrary Python library by its name alone. Before serving the backend the runner inspects the installed distributions for a second plugin entry point or passport. A mistaken Python requirement could already have downloaded that package.

## Use the API alone

Copy the project. In the copy, keep just this independent tree in `src/maxitor_dashboard/navigation.yaml`.

<!-- quote: packages/maxitor-plugin-dashboard/src/maxitor_dashboard/navigation.yaml -->
```yaml
navigation: 4
nodes:
  - id: dashboard
    attach: root
    title: Dashboard
    icon: note
    order: 510
    page: /
    roles: [member]
    opens: enter
    children:
      - id: overview
        title: Overview
        icon: note
        order: 10
        page: /overview
        roles: [member]
```

The following commands make that edit and check it.

```bash
cp -R "$project" api-only
python - <<'PY'
from pathlib import Path
import yaml

path = Path("api-only/src/maxitor_dashboard/navigation.yaml")
tree = yaml.safe_load(path.read_text())
tree["nodes"] = [node for node in tree["nodes"] if node["attach"] == "root"]
path.write_text(yaml.safe_dump(tree, sort_keys=False))
PY
maxitor plugin check api-only --core 4.28.0
```

Expect success without Notes. In an independent action use the [provider resource](../../../packages/maxitor-plugin-dashboard/src/maxitor_dashboard/provider_gateway.py). Check `available` before offering the operation. When Notes is connected, discovery returns `{"available":true,"attachments":{}}`. Read the item through the resource as the current member. An API-only integration adds no pages to Notes.

The practice copy demonstrates the declaration and navigation change. Dashboard's existing `/item` action specifically protects its contextual page and still requires `item-dashboard`. Keep that check. A separate API-only action has its own permissions and checks the provider's response independently.

### Test the resource without a page

Save this example as `check_api.py`. It runs the installed resource against an in-memory HTTP transport. Both members see the same positive connection flag. The simulated provider returns a title only for the first member. The second receives a refusal even though the connection is available. The credentials here are test labels.

<!-- quote: tests/scripts/test_tutorial_quotes.py -->
```py
def test_api_only_read():
    import asyncio
    from unittest.mock import patch

    import httpx
    from maxitor_dashboard.provider_gateway import ItemUnavailableError, ProviderGatewayController
    from pydantic import SecretStr

    def respond(request):
        if request.url.path == "/api/v1/gateway/availability":
            return httpx.Response(200, json={"available": True, "attachments": {}})
        assert request.url.path == "/p/notes/api/atlas/lists/list_items"
        if request.headers["authorization"] == "Bearer allowed":
            return httpx.Response(200, json={"entries": [{"key": "7", "title": "Cedar"}], "next": None})
        return httpx.Response(404)

    url = "https://gateway.invalid"
    provider = ProviderGatewayController(url, transport=httpx.MockTransport(respond))
    with patch.dict("os.environ", MAXITOR_GATEWAY_URL=url):
        for actor in ("allowed", "denied"):
            credential = SecretStr(actor)
            access = asyncio.run(provider.availability("atlas", credential))
            assert access.available and access.attachments == {}
            try:
                page = asyncio.run(provider.items("atlas", credential, after=None, at=None))
                assert actor == "allowed" and page.entries[0].title == "Cedar"
            except ItemUnavailableError as error:
                assert actor == "denied" and error.status == 404
```

```bash
python -c 'from check_api import test_api_only_read; test_api_only_read()'
```

The assertions pass silently. In a running plugin use `await` in your resource and the original credential for the current request. Only the test uses a simulated transport.

## Attach a page

Dashboard's original navigation has one more entry under `nodes`.

<!-- quote: packages/maxitor-plugin-dashboard/src/maxitor_dashboard/navigation.yaml -->
```yaml
  - id: item-dashboard
    attach: notes:item
    title: Dashboard
    icon: note
    order: 120
    page: /items/{item_id}
    roles: [member]
```

The parent supplies `item_id`. The page belongs to Dashboard. Its URL is `/w/atlas/dashboard/items/{item_id}`. The host filters by role and checks the current item. If the provider removes the parent or changes the inherited key, only that branch and its descendants disappear. The API and Overview can remain available. A malformed local entry still fails validation even while Notes is absent.

## Check with a compatible provider

Place the reviewed Notes 0.23.1 wheel in `provider/`. Keep Notes outside the consumer environment. Build a local catalog with that wheel's digest and pass the extension version on the command line. Use a wheel you have already reviewed.

```bash
python - <<'PY'
import hashlib
import json
from pathlib import Path

wheel = Path("provider/maxitor_plugin_template-0.23.1-py3-none-any.whl")
entry = {
    "id": "io.github.bystrovmaxim.notes",
    "version": "0.23.1",
    "wheel": str(wheel),
    "sha256": hashlib.sha256(wheel.read_bytes()).hexdigest(),
}
catalog = {"releases": [entry]}
Path("catalog.json").write_text(json.dumps(catalog))
PY
for folder in required api-only "$project"
do
  maxitor plugin check "$folder" --core 4.28.0 --extension events=1.5.0 --event-catalog catalog.json
done
```

All three checks should print `the plugin fits maxitor 4.28.0`. The checker resolves required providers from the catalog. An optional provider can be absent during validation. To test the identity and range of an optional match directly, run this check against the two passports.

```bash
python - <<'PY'
from dataclasses import replace
from pathlib import Path
from maxitor_plugin_sdk.checks import read_plugin
from maxitor_plugin_sdk.compat import PluginPassport, decide
from maxitor_plugin_sdk.core_target import select_core
from maxitor_plugin_sdk.events.inventory import read_catalogs
from maxitor_plugin_sdk.extensions.release import Release

passport, problems = read_plugin(Path("maxitor_plugin_dashboard-1.0.0"))
assert not problems
consumer = PluginPassport.of(passport)
catalog = read_catalogs([Path("catalog.json")])
provider, = catalog.plugins
edge, = consumer.dependencies
assert edge.matches(provider)
assert not edge.matches(replace(provider, id="org.unrelated.notes"))
assert not edge.matches(replace(provider, name="another"))
assert not edge.matches(replace(provider, version="1.0.0"))
core = select_core("4.28.0").passport
assert not decide(core, [consumer, provider], extensions=[Release("events", "1.5.0")])
older = replace(core, reads={**core.reads, "plugin-passport": [3, 4, 5]})
print([problem.kind for problem in decide(older, [consumer])])
PY
```

Expect `['format']` for the simulated older reader. A different package with the same name cannot satisfy the dependency. A new connection that would close an active cycle is refused with the complete chain. Correct the declaration before trying again.

## Read as the current member

Dashboard uses the original request credential inside a backend resource. The runner supplies `MAXITOR_GATEWAY_URL`. The SDK asks about the full ID.

<!-- quote: packages/maxitor-plugin-dashboard/src/maxitor_dashboard/provider_gateway.py -->
```py
        client = GatewayClient(organization, credential.get_secret_value(), transport=self._transport)
        try:
            return await client.availability("io.github.bystrovmaxim.notes")
        except AvailabilityError as error:
            if error.retryable:
                raise ProviderUnavailableError from None
            raise ItemUnavailableError from None
```

For a connected page the [read action](../../../packages/maxitor-plugin-dashboard/src/maxitor_dashboard/actions/read_item_action.py) requires both `available` and `attachments["item-dashboard"]`. It requests `GET /p/notes/api/atlas/lists/list_items` with the verified organization and the original bearer. Only the proxy calls `POST /api/v1/gateway/exchange`.

<!-- quote: packages/maxitor-plugin-dashboard/src/maxitor_dashboard/provider_gateway.py -->
```py
                reply = await client.get(
                    f"{self._origin}/p/notes/api/{organization}/lists/list_items",
                    headers={"Authorization": "Bearer " + credential.get_secret_value()},
                    params=query,
                )
```

[Notes](../../../packages/maxitor-plugin-template/src/maxitor_notes/actions/list_items_action.py) returns authorized `entries` and a `next` cursor. Dashboard requests 200 at a time, passes `next` as `after` and carries `at` for a historical read. It checks the exact key and rechecks the attachment before returning only `key` and `title`. A current refusal applies at any historical moment. Never log tokens, follow redirects with credentials or send browser cookies to a provider.

| What happened | How the consumer responds |
| --- | --- |
| No connection | Keep Overview usable. The administrator can see the cause in plugin details. |
| Selected item denied, deleted or absent from the complete list | Return the same 404 without the title. Clear stale content. Use [`usePageUnavailable()`](../core-api.md#discover-a-connection) with the exact scope. |
| Interrupted list, repeated cursor, stopped provider or unavailable verifier | Show Retry. Authorize each retry against the same source. Never silently switch to a service identity, another release or direct SQL. |

## Try both installation orders

Use the [local marketplace](../../how-to/run-the-core-locally.md) with the events profile and the original released packages. The practice copies share one version number and are only for validation.

1. As administrator, install Dashboard first in one new organization. Open Overview. In a second organization install Notes first and create two named items.
2. Preview the other installation in each organization. Cancel to see the original selection unchanged, then confirm a fresh preview. Create two items in the first organization.
3. As a member, expand each Notes item. Open Dashboard after Draft and Published. Each page shows the corresponding title. Save one link.
4. Disable Notes in the first organization. The next denied read or tree refresh clears the page. The saved link shows **No such page**. Overview still works and the second organization keeps its own pages. Enable Notes again and check that the attachment returns once.
5. Disable Dashboard. Notes keeps Draft and Published. Enabling Dashboard restores its page. A dependency gives no right to prevent item deletion, access provider tables or read the organization journal.

## Declare the dependency

Choose a required dependency when your plugin needs the writer to operate. The optional Dashboard example reads titles on demand. For a separate task plugin that maintains a search index, subscribe to the writer's declared changes and handle retries. A required subscription also needs the events extension.

The [observer fixture](../../../packages/maxitor/maxitor-core/tests/events_host/fixtures/notes_observer/app.py) uses these entries in a format 5 passport. Choose the verified writer range for your plugin. Here Notes must already be installed and enabled in the same organization.

<!-- quote: packages/maxitor/maxitor-core/tests/events_host/fixtures/notes_observer/maxitor-plugin.yaml -->
```yaml
dependencies:
  - extension: events
    version: ">=1.0,<2"
  - id: io.github.bystrovmaxim.notes
    version: ">=0.19,<1"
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

## Keep a published object available

Dashboard can handle an item that disappears. A task with a required review note may need a stronger rule. The [protected reference guide](../protected-references.md) shows how Tasks declares a direct use of the published note, opens the exact lifetime and releases it when the attachment is removed. It also covers Projects with a required provider. Both packages can use the same Notes release without adding tables for each consumer.

Use passport 7 for this operation. The provider checks the local protection records before a destructive publication, including rollback. Keep the event subscription below if the plugin also needs to react to changes.

## Receive a change

The observer accepts `ItemRenamedEvent` on `/events/item-renamed`. `ObserveRenamedAction` receives the item id and both titles. Use those supplied values, even if the user has renamed the item again. Do not call Notes with a worker token. See [matching and version changes](../../extensions/events/plugins.md#choose-the-recipients) for the optional `revision` field and wildcard behavior.

For a stateful effect, follow the [Notes subscription to the core](../../../packages/maxitor-plugin-template/src/maxitor_notes/maxitor-plugin.yaml). Its `InvitationAcceptedAction` checks the route and organization, opens a write transaction and calls the SDK's [ClaimEventAction](../../../packages/maxitor-plugin-sdk/src/maxitor_plugin_sdk/events/handled_events.py) through `box`.

<!-- quote: packages/maxitor-plugin-template/src/maxitor_notes/actions/invitation_accepted_action.py -->
```py
        if ctx.get("user.receiver") != INVITATION_RECEIVER or params.fields.organization_id != ctx.get(
            "user.organization_id"
        ):
            raise AccessDenied(FORBIDDEN_OBJECT)
        organization = UUID(params.fields.organization_id)
        storage = cast(NotesStorage, connections[NOTES_CONNECTION_KEY])
        async with storage.write_transaction():
            claim = await box.run(ClaimEventAction, ClaimEventParams(
                organization_id=organization, event=params,
            ), {RECEIPTS: storage})
            if claim.apply:
                await storage.count_invitation(organization)
        return ReceivedResult(id=params.id, received=True)
```

The SDK checks the signed recipient against the enabled installation before touching a receipt. A late request for a removed installation cannot change its replacement. The receiver increments the count only when `claim.apply` is true. Its transaction commits the receipt and count together. A valid retry returns the same ID and `received: true` without another increment. The [receiver test](13-tests.md#event-receivers) checks this behavior.

<!-- quote: packages/maxitor-plugin-template/tests/test_invitation_receiver.py -->
```py
        for row, expected in [(a, 1), (a, 1), (b, 2), (a, 2)]:
            reply = deliver(row)
            assert reply.status_code == 200, reply.text
            assert reply.json() == {"id": row["id"], "received": True}
            assert count(ATLAS) == expected and count(BIRCH) == 0
```

To inspect all submitted plugin fields as an administrator, install [Event Log](../../extensions/events/journal.md) and approve the organization scope separately. An ordinary wildcard never grants that access.

## Subscribe to an optional provider

Suppose your plugin counts item changes. It can start at zero and work before Notes is installed. Each new addition or rename should increase that count once while the connection is active.

The [standalone observer](../../../packages/maxitor/maxitor-core/tests/events_host/fixtures/optional_observer/src/optional_observer/app.py) uses passport 6 and `sdk: 2`. Its guarded receiver requires Maxitor `>=4.28,<5` and `maxitor-plugin-sdk>=2.5,<3`. Put `optional: true` on the direct plugin dependency alone. The events extension remains mandatory at `>=1.5,<2`. The observer declares two independent rules.

<!-- quote: packages/maxitor/maxitor-core/tests/events_host/fixtures/optional_observer/src/optional_observer/maxitor-plugin.yaml -->
```yaml
dependencies:
  - extension: events
    version: ">=1.5,<2"
  - id: io.github.bystrovmaxim.notes
    name: notes
    version: ">=0.23,<1"
    optional: true
database:
  schema: optional_observer/schema.yaml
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

### Check without Notes, then with its wheel

Keep the practice directory and `catalog.json` from [the provider check](#check-with-a-compatible-provider). The following command uses your synced checkout to build private examples in this directory. Each version has its own source project, wheel and exported contract. The checker reads the project and compares it with provider wheels. You can leave every provider outside the consumer environment.

```bash
env -u VIRTUAL_ENV uv run --project "$GNOMON" --frozen --no-sync python - <<'PY'
import os
import runpy
from pathlib import Path

source = Path(os.environ["GNOMON"]) / "packages/maxitor/maxitor-core/tests/events_host/optional_build.py"
builder = runpy.run_path(str(source))
variants = ["standalone", "mixed", "writer", "separate", "grouped"]
wheels = builder["build"](Path.cwd(), variants)
builder["writer_catalog"](wheels)
PY
```

First omit the catalog entirely.

<!-- check: pending -->
```bash
maxitor plugin check optional/standalone/project --core 4.28.0 --extension events=1.5.0
```

Expect exit 0 and two lines marked `pending` with `provider contract unavailable`. Maxitor already checks both local actions, their routes, roles, envelopes and filters. Now supply the catalog with Notes 0.23.1.

<!-- check: connected -->
```bash
maxitor plugin check optional/standalone/project --core 4.28.0 --extension events=1.5.0 --event-catalog catalog.json
```

Both lines now say `compatible` and the command exits 0. This tells you what that wheel can supply. To start delivery in an organization, review the proposed access in **Settings → Plugins** and enable both compatible releases there. The administrator can inspect each rule and its current reason. A working API connection alone grants no event access.

### Keep a second writer required

The mixed observer adds a core invitation and `ItemAddedEvent` from a different plugin, `io.test.optional-writer`. Notes remains optional. Run this check independently of the standalone installation.

<!-- check: mixed-missing -->
```bash
maxitor plugin check optional/mixed/project --core 4.28.0 --extension events=1.5.0 --event-catalog catalog.json
```

Expect exit 1 and `io.test.optional-writer is not installed`. The builder kept this writer in a separate catalog. Supply both catalogs.

<!-- check: mixed -->
```bash
maxitor plugin check optional/mixed/project --core 4.28.0 --extension events=1.5.0 --event-catalog catalog.json --event-catalog optional/writers.json
```

Expect exit 0 with two compatible Notes rules. In a separate organization install and enable the required writer first. All three sources share one ordered queue and one saved position for this subscriber.

## Choose one list or separate rules

Use separate rules if additions are useful before renames are available. If your feature needs both, replace the entire `receives` list with one rule. Its single receiver must accept both named inputs. The [observer's `GroupedParams`](../../../packages/maxitor/maxitor-core/tests/events_host/fixtures/optional_observer/src/optional_observer/app.py) shows the union.

<!-- example: grouped -->
```yaml
receives:
  - from: io.github.bystrovmaxim.notes
    events: [ItemAddedEvent, ItemRenamedEvent]
    channels: [business]
    levels: [info]
    receiver: /events/items
```

Try this choice against the test writer instead of Notes. Version 1.0.0 offers only additions. Both commands exit 0 because this writer is optional in these two projects.

<!-- check: separate -->
```bash
maxitor plugin check optional/separate/project --core 4.28.0 --extension events=1.5.0 --event-catalog optional/writers.json
```

The first rule is `compatible`. The second is `incompatible` because a public rename offer is missing. The grouped project uses a single rule.

<!-- check: grouped -->
```bash
maxitor plugin check optional/grouped/project --core 4.28.0 --extension events=1.5.0 --event-catalog optional/writers.json
```

The whole list is `incompatible`. It receives no additions either. When the selected writer supports both events, both separate rules or the single grouped rule can become active. Each matching event still produces one copy. [Compare the two choices](../../extensions/events/plugins.md#choose-which-events-must-work-together).

## Check a refused subscription

In a copy, replace only the first rule's `from` with an undeclared ID. Save this one-line change as `refused.yaml` in the practice directory.

<!-- example: refused-subscription -->
```yaml
from: io.example.missing
```

```bash
cp -R optional/standalone/project invalid
python - <<'PY'
from pathlib import Path
import yaml

path = Path("invalid/src/optional_observer/maxitor-plugin.yaml")
doc = yaml.safe_load(path.read_text())
doc["events"]["receives"][0].update(yaml.safe_load(Path("refused.yaml").read_text()))
path.write_text(yaml.safe_dump(doc, sort_keys=False))
PY
```

<!-- check: invalid -->
```bash
maxitor plugin check invalid --core 4.28.0 --extension events=1.5.0
```

Expect exit 1 with `events: io.example.missing must be the core or a direct dependency`. The unchanged exported contract also records the original writer. Correct the declaration and regenerate the evidence before packaging.

## Check the gap and return

For an end-to-end check with a controlled clock, follow [Prepare and Packaged proof](../../../specs/094-optional-event-subscriptions/quickstart.md#packaged-proof) in a separate terminal at the checkout root. This exercise needs local Docker. It starts an isolated host, runs `check --group optional` with the specified root and writes `$RUN_DIR/optional.json`. Read the result before stopping the stand.

```bash
python - "$RUN_DIR/optional.json" <<'PY'
import json
import sys
from pathlib import Path

timeline = json.loads(Path(sys.argv[1]).read_text())["timeline"]
print(timeline["optional_copies"], timeline["effects"], timeline["replay_copies"])
PY
```

Expect `[0, 1, 0, 1] 2 0`. The four writes explain the two saved changes.

| When the event was written (UTC) | Copies | Why |
|---|---:|---|
| Just before 10:00 | 0 | The two rules have yet to start. |
| 10:00 | 1 | The reviewed rules start at this instant. |
| 10:15 | 0 | The observer withdrew both rules at 10:10. Notes stayed enabled. |
| 10:20 | 1 | Restored rules begin a fresh period. |

The observer's **Events processed** count reaches 2. Sending the 10:15 write after the return still gives zero copies. Replaying all four IDs after restart adds no copies. See [how a gap affects delivery](../../extensions/events/plugins.md#follow-an-interruption-in-coverage). Stop the isolated host with `uv run --frozen --extra dev python "$HOST" stop --root "$RUN_DIR"`.
