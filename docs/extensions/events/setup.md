# Set up the events extension

[Organization events](index.md) · [Author guide](plugins.md) · [Administration](operations.md)

Maxitor 4.28.0 accepts core passport format 2. Its toolchain uses SDK 2.5.0. The platform operator installs `maxitor-extension-events` 1.5.0 for the installation. Each organization chooses its own plugins. The marketplace offers Notes 0.21.0 and Event Log 1.3.0 separately. Each requires `events >=1.4,<2`. Only an organization administrator can approve the [journal](journal.md). An extension runs trusted code in the core process and has a separate database identity. Review its source and dependencies as carefully as a core update.

## Run an isolated example

Start at the checkout root with Python 3.12, uv, Node 22, npm, Docker on a local Unix socket, the pinned AOA submodule and Git object `a8c282dd` for the baseline. Use a clean shell without database variables. The [driver](../../../packages/maxitor/maxitor-core/tests/events_host/stand.py) provisions a private PostgreSQL 16 instance and Linux service accounts. It rejects non-local Docker contexts and existing data roots. Reserve the folder until the last exercise. No production credentials are needed.

```sh
export RUN_DIR="$(mktemp -d)"
export CORE=packages/maxitor/maxitor-core
export HOST="$CORE/tests/events_host/stand.py"
uv run --frozen --extra dev python "$HOST" prepare --root "$RUN_DIR"
export CORE_VERSION="$(cat "$RUN_DIR/core-version")"
export PATH="$RUN_DIR/host/bin:$PATH"
maxitor extension check "$RUN_DIR/wheels/maxitor_extension_events-1.5.0-py3-none-any.whl" --core "$CORE_VERSION"
maxitor plugin check packages/maxitor-plugin-template --core "$CORE_VERSION" --extension events=1.5.0 --event-catalog "$RUN_DIR/catalog.json"
maxitor plugin check packages/maxitor-plugin-event-log --core "$CORE_VERSION" --extension events=1.5.0 --event-catalog "$RUN_DIR/catalog.json"
```

Expect `maxitor-extension-events id=events version=1.5.0 core=4.28.0`, a SHA-256, seven settings, three sockets and two successful plugin checks. The setup below uses the Linux bundle. The CLI on your host only inspects those artifacts. For an interactive marketplace use [the local stand](../../how-to/run-the-core-locally.md) in a separate shell instead.

## Check an optional subscriber

Use the private [standalone observer](../../../packages/maxitor/maxitor-core/tests/events_host/fixtures/optional_observer)
from the checkout. Its two Notes subscriptions can wait for a provider. Run these checks in the same shell
before you install any plugin.

```sh
export EVENTS_VERSION=1.5.0
export OBSERVER="$CORE/tests/events_host/fixtures/optional_observer"
"$RUN_DIR/host/bin/maxitor" plugin check "$OBSERVER" --core "$CORE_VERSION" --extension "events=$EVENTS_VERSION"
"$RUN_DIR/host/bin/maxitor" plugin check "$OBSERVER" --core "$CORE_VERSION" --extension "events=$EVENTS_VERSION" --event-catalog "$RUN_DIR/catalog.json"
```

Both commands exit 0. With no catalog the first reports `pending` twice. With the Notes wheel the second
reports `compatible` twice. Each line identifies one declaration. The [author guide](plugins.md#choose-which-events-must-work-together)
explains which fields a receiver must accept. A wrong receiver path fails both checks.

The **mixed** observer also receives a core event and needs the required writer `io.test.optional-writer`.
Supply that writer's reviewed wheel in a separate catalog with another `--event-catalog` and install
the writer first. Without it the mixed check exits 1, even with Notes available. The optional exercise
below prepares this catalog and runs both cases in separate installations.

## Approve the extension

Check `bundle/manifest.json`, `events.yaml` and `empty.yaml` in the generated folder. The [bundle builder](../../../packages/maxitor/maxitor-core/tests/events_host/build.py) reads the exact deployed core wheel, compatible dependency wheels and the independently built extension. The manifest pins filenames, distributions, versions and hashes. Paths in the profile are relative to its directory. Compare the release with a trusted build record before authorizing it. A digest alone cannot identify a trusted publisher.

```sh
python - "$RUN_DIR" <<'PY'
import hashlib, json, sys
from pathlib import Path
import yaml

root = Path(sys.argv[1])
profile = yaml.safe_load((root / "events.yaml").read_bytes())
empty = yaml.safe_load((root / "empty.yaml").read_bytes())
assert empty == {"core": profile["core"], "extensions": []}
manifest = root / profile["core"]["manifest"]
def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
assert digest(manifest) == profile["core"]["sha256"]
pins = json.loads(manifest.read_bytes())
for pin in [pins["core"], *pins["dependencies"]]:
    assert digest(manifest.parent / pin["wheel"]) == pin["sha256"]
extension, = profile["extensions"]
assert digest(root / extension["wheel"]) == extension["sha256"]
print(pins["core"]["version"], extension["version"], digest(manifest), extension["sha256"])
PY
```

Compare the [core catalog](../../../packages/maxitor/maxitor-core/maxitor/core/extension-sockets.yaml), [extension request](../../../packages/maxitor-extension-events/src/maxitor_events/maxitor-extension.yaml) and your own authorization. Each socket has capacity one and admits only `events`. Approve these entries under the verified wheel in the profile.

```yaml
sockets:
  events-accept: [accept, inspect, skip, report]
  core-reads: [version-events, enabled-plugins]
  worker: [deliver]
settings:
  MAXITOR_EVENTS_MAX_BATCH: "100"
  MAXITOR_EVENTS_MAX_PER_SECOND: "100"
  MAXITOR_EVENTS_KEEP_DELIVERED_DAYS: "7"
  MAXITOR_EVENTS_QUEUE_ALERT_DEPTH: "10"
  MAXITOR_EVENTS_QUEUE_ALERT_SECONDS: "30"
  MAXITOR_EVENTS_ATTEMPT_ALERT_COUNT: "3"
  MAXITOR_EVENTS_PENDING_ALERT_BYTES: "1048576"
```

The host checks the full grant set. This release runs acceptance, inspection, private reads, worker delivery and the private skip operation. The private `report` operation accepts process health independently of event submission.

All seven settings are decimal strings. The batch limit is at most 100. Retention can be zero. Other limits must be positive, with the pending alert strictly below 8 MiB. The rate applies across processes sharing a writer. HTTP 429 means that the request did not receive a new decision. Retry with the original ids. A registry outage or missing current partition returns HTTP 503. Already confirmed ids remain safe to retry.

The web process stores a SHA-256 verifier for each configured installer, runner and worker key in [platform storage](../../../packages/maxitor/maxitor-core/schema/platform/README.md). The issuer and the acceptance route check revocation. Restarting with the same digest preserves a revocation. Rotate by updating the owning process's protected key file and the corresponding verifier in web configuration, then restart the services. See the [process settings](../../../specs/091-plugin-events/contracts/operations.md#operator-settings). The web signing key stays in web.

The operator can refuse the entire extension. Removing a requested right does not create a partial installation. The installer refuses a missing `skip` grant or a mismatched digest before switching the active selection. Keep the prior selection and verify its passport after any failure. The procedure below exercises rejection on a separate fixture.

## Select a build

```sh
uv run --frozen --extra dev python "$HOST" run --root "$RUN_DIR" -- maxitor setup --profile "$RUN_DIR/events.yaml"
uv run --frozen --extra dev python "$HOST" start --root "$RUN_DIR"
uv run --frozen --extra dev python "$HOST" check --root "$RUN_DIR" --group admission
```

Setup selects the verified build and prepares migrations. Starting the web service activates its handlers. Expect `Prepared events 1.5.0` and a loopback address. The admission exercise checks the old and new installers, a refused profile, a damaged selection, compatibility and a separate installation without events. Read `admission.json` for `passport: 2` and the selected SDK versions. A failed setup must leave the previously served generation usable. A damaged selection at startup must fail closed.

**Without delivery.** The generated `empty.yaml` pins the same core with `extensions: []`. On a separate clean Linux installation with that bundle and its installer environment, the equivalent setup command is `maxitor setup --profile "$RUN_DIR/empty.yaml"`. The example driver reserves its main instance for the events profile. Its admission group tests the empty path separately. Start the plain web service without the worker or event keys. Ordinary logging and legacy Notes 0.18.0 still work. An installed dependency on `events` blocks removal, even when disabled.

**Adding optional subscriptions.** Use Maxitor 4.28.0, SDK 2.5.0 tools and events 1.5.0 together.
Upgrade the core registry and extension with their existing data. Keep the prior release available until
you verify its pending deliveries, saved receipts and access decisions after migration. A format 5 writer
such as Notes can stay in place. A subscriber moving from a required connection needs a new format 6
release and a [review of the pending work](operations.md#changing-the-installation).

**Upgrades.** Keep 4.22.0 tools with SDK 1.11.0 while they serve a format 1 core. Upgrade the core, SDK, installer and runner together. New tools reject format 1 before plugin admission. Review [plugin compatibility](../../plugins/compatibility.md) before changing a running version. An old journal that expects `detail` needs a coordinated data migration and new approval. Never discard its queued events to force a switch.

## Process credentials

Keep `MAXITOR_INSTALLER_DSN` in setup and the installer. Web uses `MAXITOR_CORE_DSN`. Each process reads the same `MAXITOR_EXTENSIONS_DIR` selection. Provision different service keys in owner-only files. Configure `MAXITOR_EVENTS_CORE_URL` to point to the serving core. The following names describe separate environments.

| Process | Key file | Related setting on web |
| --- | --- | --- |
| Web | `MAXITOR_EVENTS_WEB_KEY_FILE` | The web process owns this key |
| Installer | `MAXITOR_EVENTS_INSTALLER_KEY_FILE` | `MAXITOR_EVENTS_INSTALLER_KEY_SHA256` |
| Runner | `MAXITOR_EVENTS_RUNNER_KEY_FILE` | `MAXITOR_EVENTS_RUNNER_KEY_SHA256` |
| Delivery worker | `MAXITOR_EVENTS_WORKER_KEY_FILE` | `MAXITOR_EVENTS_WORKER_KEY_SHA256` |

Use the SHA-256 of each file's exact bytes. The [local launcher](../../../scripts/core-stand.sh) shows the setup. The runner supplies `MAXITOR_PLUGIN_RELEASE` and `MAXITOR_EVENTS_GENERATION` to receivers and `MAXITOR_EVENTS_DEPLOYMENT` to eligible writers. Plugin authors never need the extension role password.

## Run delivery

Start the approved core web process first. Run the worker under a separate supervisor with the same `MAXITOR_EXTENSIONS_DIR` selection and access to its protected events profile. Supply the worker's own `MAXITOR_EVENTS_WORKER_KEY_FILE` and configure the corresponding `MAXITOR_EVENTS_WORKER_KEY_SHA256` verifier in web. Keep installer credentials, the web signing key and the core database login out of the worker environment. The database address must contain no credentials, query or fragment. The extension obtains its private login from the prepared deployment.

```sh
export MAXITOR_EVENTS_CORE_URL=http://127.0.0.1:8020
export MAXITOR_EVENTS_DATABASE_URL=postgresql://127.0.0.1:5432/maxitor
maxitor-core worker events
```

The [launcher](../../../packages/maxitor/maxitor-core/maxitor/core/extensions/event_worker.py) checks the selected wheel, migration ledger and web generation before delivery. It imports the verified extension before creating the writer, so delivery can use the writer’s existing AOA graph. It performs no setup. The supervisor must restart the worker after a selection change. The worker prepares tomorrow's UTC partition and removes only closed days whose last resolution has passed the configured retention period. One unresolved position protects the entire day. Permanent decisions and plugin results survive cleanup.

After recovery, compare `GET /api/v1/core/passport` with the pinned release, confirm active coverage in Settings and check that the worker resolves an outstanding position. Follow [deployment recovery](../../how-to/run-the-core-locally.md#recover-an-extension-deployment) if the selected files or migration ledger disagree.

## Verify optional delivery

After setup and startup, run this group once on the disposable installation. It uses the private test
wheels and writes `optional.json` under `RUN_DIR`.

```sh
uv run --frozen --extra dev python "$HOST" check --root "$RUN_DIR" --group optional
```

Compare [coverage and saved results](plugins.md#follow-an-interruption-in-coverage) with the report.
For the Settings dialogs, follow the [separate browser procedure](../../../specs/094-optional-event-subscriptions/quickstart.md#browser-proof)
in a fresh checkout with an isolated stand and file outbox. After preparing that environment, run

```sh
node packages/maxitor/maxitor-core/web/scripts/check-core.mjs --optional-events
```

Record the commit and the browser result separately. The host exercise covers the empty catalog.
The browser checks an actual administrator's review, recovery and access restrictions.
The [pre-PR script](../../../scripts/check_before_pr.sh) leaves this stand and journey to the operator.

## Finish the exercise

Keep this shell open for the [four entries](journal.md#four-entries-in-atlas) and [blocked queue](operations.md#reproduce-the-operator-check). After collecting the reports, stop only this test installation.

```sh
uv run --frozen --extra dev python "$HOST" stop --root "$RUN_DIR"
```

The driver verifies ownership before removing its containers and volumes. Leave private files out of reports. Discard this disposable directory after the exercise and close the shell to remove the temporary PATH entry.
