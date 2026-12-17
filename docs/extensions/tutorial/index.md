# Writing an extension

This tutorial uses a test build with `probe-read`. Ordinary Maxitor 4.22.0 had an empty socket catalog. The 4.23.0 production build provides `events-accept`, `core-reads` and `worker` exclusively to `events`. None of those rights authorize `probe`. To install a production example follow [the events setup](../events/setup.md). Keep this tutorial's test wheels and profiles in their own folder.

[Documentation](../../README.md) · [Socket list](../../plugins/concept.md#core-extensions-and-sockets) · [Operator guide](../../how-to/run-the-core-locally.md#run-a-core-extension)

Build `probe`, an extension that saves the running Maxitor version each time the core starts. Then try to pass an extra argument to its private read. The core will reject the call. Finally, add a column and check that the first observation survives the update.

An extension runs **inside the core** for the whole installation. Use it for trusted code that needs a specific core capability. For an organization feature such as an audit view or file store, start with the [plugin tutorial](../../plugins/tutorial/index.md). A wheel digest identifies the code you reviewed. It cannot make that code safe to run.

## 1. Prepare a host and an empty project

Use one Bash shell in this repository, with Python 3.12, uv, Docker, Node and npm available and the pinned `external/aoa` submodule present. The first build downloads images and dependencies. Use a development machine. The driver creates its own PostgreSQL 16 database and two OS accounts inside Docker.

```sh
ROOT="$PWD"
RUN_DIR="$(mktemp -d)"
PROJECT="$(mktemp -d)"
HOST="$ROOT/packages/maxitor/maxitor-core/tests/extension_host/stand.py"
uv sync --frozen --all-extras --all-packages
stand() {
  local operation="$1"
  shift
  (cd "$ROOT" && "$ROOT/.venv/bin/python" "$HOST" "$operation" --root "$RUN_DIR" "$@")
}
stand prepare
MAXITOR="$RUN_DIR/host/bin/maxitor"
CORE="$(cat "$RUN_DIR/core-version")"
TARGET="$RUN_DIR/bundle/maxitor-$CORE-py3-none-any.whl"
ORDINARY="$RUN_DIR/ordinary/maxitor-$CORE-py3-none-any.whl"
cd "$PROJECT"
mkdir -p src/maxitor_probe/migrations "$RUN_DIR/wheels/tutorial"
```

Look for `Clean visit` and the loopback URL. The driver stops the core after that visit. Its installed reviewer and `$TARGET` use the same test build. `$ORDINARY` has the same version and declares the three [events sockets](../events/index.md#approve-the-extension). The `probe-read` socket requires the test build. The driver also builds reference wheels for its own tests. Every profile below uses **your** wheel in `wheels/tutorial/`.

## 2. Declare the package and the permission

The installer finds `probe` in the wheel's `maxitor.extensions` entry points. Its name must match the passport ID. The distribution has a separate name, `maxitor-extension-probe`. Keep the release numbers in the package and passport identical.

```sh
cat > pyproject.toml <<'TOML'
[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[project]
name = "maxitor-extension-probe"
version = "1.0.0"
requires-python = ">=3.12"
dependencies = ["maxitor[core]>=4.22,<5"]
classifiers = ["Private :: Do Not Upload"]

[project.entry-points."maxitor.extensions"]
probe = "maxitor_probe:bind"

[tool.hatch.build.targets.wheel]
packages = ["src/maxitor_probe"]
TOML

cd src/maxitor_probe
cat > maxitor-extension.yaml <<'YAML'
id: probe
version: "1.0.0"
core: ">=4.22,<5"
database:
  migrations: migrations/
settings:
  - name: MAXITOR_PROBE_LABEL
    secret: false
  - name: MAXITOR_PROBE_KEY
    secret: true
sockets:
  probe-read: [version]
YAML
```

The [test socket](../making-a-socket.md) admits only `probe` and has one slot. Its `version` right permits `read_version()` with no arguments. The result has just one field. Both settings are required even in 1.0, which only stores the version. Never place the secret value in the passport, wheel or source tree.

## 3. Give the extension its own history

Setup reserves `ext_probe.extension_migrations` and gives the extension its own PostgreSQL login. The first **start** applies numbered SQL files with that login. Each successful file and its ledger entry commit together. Keep committed files byte for byte, even when changing just a comment.

```sh
cat > migrations/0001_observations.sql <<'SQL'
CREATE TABLE observations (
    id uuid PRIMARY KEY NOT NULL,
    core_version text NOT NULL,
    created_at timestamptz NOT NULL,
    updated_at timestamptz NULL
);
COMMENT ON TABLE observations IS 'One observation per connection.';
COMMENT ON COLUMN observations.id IS 'Unique observation ID.';
COMMENT ON COLUMN observations.core_version IS 'Version returned by the core.';
COMMENT ON COLUMN observations.created_at IS 'Time of the observation.';
COMMENT ON COLUMN observations.updated_at IS 'Last edit time. NULL until edited.';
SQL

cat > history.py <<'PY'
from datetime import datetime
from uuid import UUID

from aoa.action_machine.domain import BaseCoreEntity, BaseDomain
from aoa.action_machine.intents.entities import entities
from aoa.action_machine.intents.entity import entity
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.resources.postgres import PostgresStorage
from pydantic import Field


class ProbeDomain(BaseDomain):
    name = "probe"
    description = "Observations of the running core"
    events = ()


@entity(description="One observation per connection.", domain=ProbeDomain)
class ObservationCoreEntity(BaseCoreEntity):
    id: UUID = Field(description="Unique observation ID.")
    core_version: str = Field(description="Version returned by the core.")
    created_at: datetime = Field(description="Time of the observation.")
    updated_at: datetime | None = Field(description="Last edit time. NULL until edited.")


@meta(description="Private history of observed releases")
@entities(ObservationCoreEntity)
class ObservationStorage(PostgresStorage):
    async def record(self, row: ObservationCoreEntity) -> None:
        await self._execute(
            "INSERT INTO observations (id, core_version, created_at, updated_at) "
            "VALUES ($1, $2, $3, $4)",
            (row.id, row.core_version, row.created_at, row.updated_at),
        )
PY
```

Use one AOA action to write the row. The host supplies a connection scoped to this extension and the two declared settings. The action checks that the key arrived wrapped as a secret. Only the observation ID leaves the action.

```sh
cat > record.py <<'PY'
from datetime import UTC, datetime
from typing import cast
from uuid import UUID, uuid4

from aoa.action_machine.context.context_view import ContextView
from aoa.action_machine.intents.aspects import summary_aspect
from aoa.action_machine.intents.check_roles import GuestRole, check_roles
from aoa.action_machine.intents.connection import connection
from aoa.action_machine.intents.context_requires import context_requires
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.model import BaseAction, BaseParams, BaseResult, BaseState
from aoa.action_machine.resources import Connections
from aoa.action_machine.runtime.tools_box import ToolsBox
from pydantic import Field, SecretStr

from .history import ObservationCoreEntity, ObservationStorage, ProbeDomain


class RecordParams(BaseParams):
    version: str = Field(min_length=1, description="Version from the private read")


class RecordResult(BaseResult):
    id: UUID = Field(description="Saved observation ID")


@meta(description="Remember the running version", domain=ProbeDomain)
@check_roles(GuestRole)
@connection(ObservationStorage, key="history", description="Private observations")
class RecordObservationAction(BaseAction[RecordParams, RecordResult]):
    @summary_aspect("Append an observation")
    @context_requires("env.MAXITOR_PROBE_LABEL", "env.MAXITOR_PROBE_KEY")
    async def record_summary(
        self, params: RecordParams, state: BaseState, box: ToolsBox,
        connections: Connections, ctx: ContextView,
    ) -> RecordResult:
        if not isinstance(ctx.get("env.MAXITOR_PROBE_KEY"), SecretStr):
            raise ValueError("Protected key required")
        row = ObservationCoreEntity(
            id=uuid4(),
            core_version=params.version,
            created_at=datetime.now(UTC),
            updated_at=None,
        )
        await cast(ObservationStorage, connections["history"]).record(row)
        return RecordResult(id=row.id)
PY
```

## 4. Connect and try one forbidden call

Import Maxitor types only from `maxitor.core.extension_api`. The host enters `bind` after migration and exits it at shutdown. Keep the handle inside that lifetime. `@resource_action` tells the host which operation it may run on the extension's behalf.

For this test, pass a field name to a read that accepts no arguments. The test must fail if the read ever accepts it or returns a different refusal. Keep this deliberate bad call out of real extensions.

```sh
cat > __init__.py <<'PY'
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from maxitor.core.extension_api import Binding, resource_action

from .record import RecordObservationAction, RecordParams, RecordResult


async def check_limit(read_version):
    try:
        await read_version("extra")
    except PermissionError as error:
        if str(error) != "invalid_arguments: probe probe-read":
            raise
        print(f"Probe refused {error}", flush=True)
    else:
        raise AssertionError("The private read accepted an argument")


@resource_action(RecordObservationAction)
@asynccontextmanager
async def bind(binding: Binding[RecordParams, RecordResult]) -> AsyncIterator[None]:
    if binding.resource is None:
        raise ValueError("Observation storage is unavailable")
    socket = binding.sockets["probe-read"]
    result = await socket.read_version()
    await check_limit(socket.read_version)
    saved = await binding.resource(RecordParams(version=result.version))
    print(f"Probe saved {saved.id} version {result.version}", flush=True)
    yield
PY
cd "$PROJECT"
```

The first call returns the running version. The host rejects the second before it reaches the private core action. Catch only that expected refusal so an unrelated error still prevents startup.

## 5. Build and review the wheel

```sh
build_probe() {
  WHEEL="maxitor_extension_probe-$1-py3-none-any.whl"
  uv build --wheel --out-dir "$RUN_DIR/wheels/tutorial" "$PROJECT"
  PROBE="$RUN_DIR/wheels/tutorial/$WHEEL"
  "$MAXITOR" extension check "$PROBE" --core "$CORE"
}
build_probe 1.0.0
"$MAXITOR" extension check "$PROBE" --core "$CORE" --core-wheel "$TARGET"
```

Both reviews must print the same `sha256`, both setting names with their secret flags and `request probe-read.version`. They read the wheel without running `bind`. Review the code separately before approving its digest.

An explicit wheel takes precedence even at the installed version. Try four expected refusals. The helper also fails the walkthrough if an expected refusal succeeds.

```sh
expect_refusal() {
  local wanted="$1" status=0
  shift
  "$MAXITOR" extension check "$PROBE" "$@" || status=$?
  test "$status" -eq "$wanted"
}
expect_refusal 1 --core "$CORE" --core-wheel "$ORDINARY"
expect_refusal 2 --core 4.21.1
expect_refusal 1 --core 4.21.1 --core-wheel "$TARGET"
expect_refusal 1 --core 4.21.1 --core-wheel "$RUN_DIR/targets/maxitor-4.21.1-py3-none-any.whl"
```

| Target | Why review stops |
| --- | --- |
| Ordinary build, same version | Its catalog lacks `probe-read`. |
| 4.21.1 with no wheel | The installed release differs. Supply `--core-wheel`. |
| 4.21.1 with the current wheel | The wheel reports the current version. |
| Historical 4.21.1 target supplied by the stand | SDK 2 rejects its format 1 core passport before socket checks. |

Use a local wheel you trust for a different deployment. A bad target never falls back to the installed build.

## 6. Approve the exact artifacts

In a real installation the administrator verifies the release manifest against a trusted digest from the release builder, reviews the wheel and approves the minimum rights. Here you built both artifacts locally. The manifest pins the core wheel and all dependencies. The extension has its own SHA-256.

The stand has created two private files with different random values. Reference them by relative path. An operator can use `{env: PROBE_KEY}` instead if that variable is present in the **installer's** environment. Never put a secret inline.

```sh
sha256() {
  "$ROOT/.venv/bin/python" -c 'import hashlib, sys
from pathlib import Path
print(hashlib.sha256(Path(sys.argv[1]).read_bytes()).hexdigest())' "$1"
}
MANIFEST="$(sha256 "$RUN_DIR/bundle/manifest.json")"
write_profile() {
  PROFILE="$RUN_DIR/author-$1.yaml"
  cat > "$PROFILE" <<YAML
core:
  manifest: bundle/manifest.json
  sha256: "$MANIFEST"
extensions:
  - id: probe
    package: maxitor-extension-probe
    version: "$1"
    wheel: wheels/tutorial/$WHEEL
    sha256: "$(sha256 "$PROBE")"
    sockets:
      probe-read: [version]
    settings:
      MAXITOR_PROBE_LABEL: "$2"
      MAXITOR_PROBE_KEY: {file: private/$2}
YAML
}
write_profile 1.0.0 initial
cat "$PROFILE"
```

Compare the extension digest with the review output. The passport **requests** `version`. This profile independently **approves** it. Writing `probe-read: {}` in the profile would approve only the connection. For this wheel, setup would report `permission_denied: probe requires probe-read.version, missing from profile` before changing the selection. Review the request before granting it. If you decline, retain the compatible wheel and profile. Never edit the generated lock.

## 7. Start and verify both calls

```sh
stand run -- maxitor setup --profile "$PROFILE"
stand start
stand observe
CONTAINER="$("$ROOT/.venv/bin/python" -c 'import json, sys
from pathlib import Path
data = json.loads(Path(sys.argv[1]).read_text())
print("probe-" + data["id"] + "-main")' "$RUN_DIR/.extension-stand.json")"
docker exec "$CONTAINER" grep '^Probe ' /stand/serve.log
```

Look for `empty ledger, observations absent` during setup. After startup, `observe` compares the public passport with a read under the extension login. A second observation command only reads the table. It does not add a row.

```text
probe 1.0.0 observations 1 first <uuid> label None migrations 1 lock unchanged
Probe refused invalid_arguments: probe probe-read
Probe saved <uuid> version 4.23.0
```

The two UUIDs must agree. The trusted driver can inspect this stand's container. An extension never needs Docker access.

## 8. Keep the first observation when upgrading

Release 1.1 adds a nullable label. Old observations have no label, so there is no backfill. Update the stored entity, its insert and the action together. Do not change the entry point, first migration, socket or approved right.

```sh
cd "$PROJECT"
SQL_HASH="$(sha256 src/maxitor_probe/migrations/0001_observations.sql)"
cat > src/maxitor_probe/migrations/0002_label.sql <<'SQL'
ALTER TABLE observations ADD COLUMN label text NULL;
COMMENT ON COLUMN observations.label IS 'Operator label. NULL before 1.1.';
SQL

"$ROOT/.venv/bin/python" - <<'PY'
from pathlib import Path

package = Path("src/maxitor_probe")
for path in (Path("pyproject.toml"), package / "maxitor-extension.yaml"):
    path.write_text(path.read_text().replace('"1.0.0"', '"1.1.0"'))

history = package / "history.py"
source = history.read_text().replace(
    "    created_at: datetime",
    '    label: str | None = Field(description="Operator label. NULL before 1.1.")\n'
    "    created_at: datetime",
)
source = source.replace("core_version, created_at", "core_version, label, created_at")
source = source.replace("$3, $4)", "$3, $4, $5)")
source = source.replace("row.core_version, row.created_at", "row.core_version, row.label, row.created_at")
history.write_text(source)
record = package / "record.py"
record.write_text(record.read_text().replace(
    "            created_at=",
    '            label=ctx.get("env.MAXITOR_PROBE_LABEL"),\n            created_at=',
))
PY
test "$SQL_HASH" = "$(sha256 src/maxitor_probe/migrations/0001_observations.sql)"
build_probe 1.1.0
write_profile 1.1.0 updated
cat "$PROFILE"
```

Check that the new digest matches the reviewed wheel and that the core pin and `probe-read: [version]` are unchanged. The new label and file reference take effect when the new release starts.

```sh
stand run -- maxitor setup --profile "$PROFILE"
stand restart
stand observe
docker exec "$CONTAINER" grep '^Probe ' /stand/serve.log
```

Expect `probe 1.1.0 observations 2 first <original-uuid> label updated migrations 2 lock unchanged`. The new `Probe saved` line has a **different** UUID. The driver compares every earlier row, including its version and null label, with the rows before restart. It also checks the two ledger entries. `lock unchanged` means serving preserved the selection that setup just published.

On a failed migration, repair the cause and retry a compatible release. Never delete the ledger or start a version below the committed schema floor. See [recovery](../../how-to/run-the-core-locally.md#recover-an-extension-deployment).

## 9. Stop the stand

```sh
stand stop
cd "$ROOT"
```

This stops the application and its PostgreSQL container. Protect the remaining run directory and volume as private test data. The [reference package](../../../packages/maxitor-extension-probe/README.md) also supplies a schema snapshot, an offline comparison and a graph exporter.
