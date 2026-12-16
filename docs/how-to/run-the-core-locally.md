# Run Maxitor core locally

Maxitor's core ([its README](../../packages/maxitor/maxitor-core/README.md)) on your machine: its database, its backend, its plugin installer, its plugin runner and its application with the gateway, with letters written to a folder instead of being sent. You need Docker, Node.js 22 or later, `uv` and this repository's checkout.

## Start it

```bash
./scripts/core-stand.sh up
```

The first time it starts PostgreSQL 16 in Docker on `127.0.0.1:55432`, creates the roles `maxitor_core` and `maxitor_installer` and the core's schemas as the administrator, runs the migrations as `maxitor_core`, and fills the marketplace with the template's wheel, which carries its frontend as sources. The gateway's Ed25519 key is made once in `.core-stand/gateway-key.pem`. The wheels a plugin needs that PyPI does not have yet — AOA's and `maxitor-plugin-sdk` — are built from the checkout into `.core-stand/find-links/` on every start, in under a second, so a stand folder brought to a newer `main` never builds a plugin's image against older ones. Then it starts the backend on `127.0.0.1:8020`, the plugin installer, the plugin runner and the application on `http://localhost:3000`, in the foreground; Ctrl+C stops them, and the database keeps running. Plugin wheels are kept in `.core-stand/wheels/`, the frontends' builds in `.core-stand/builds/`, each deployed version's environment file in `.core-stand/plugins/`. Each enabled plugin version runs in Docker containers of its own (`docker ps --filter label=maxitor.plugin.version`); they reach the database as `maxitor-db` on their version's network and the gateway as `host.docker.internal`.

Only one `next dev` runs in one folder: a second stand needs the first one's application stopped.

A second stand beside a first one: `MAXITOR_STAND_CONTAINER=maxitor-plugins-pg MAXITOR_STAND_DB_PORT=55433 MAXITOR_STAND_API_PORT=8021 MAXITOR_STAND_WEB_PORT=3001 ./scripts/core-stand.sh up`. Its plugin runner takes the container's name (`MAXITOR_RUNNER_NAME`): its containers are named `maxitor-<name>-<schema>-<kind>` and carry the label `maxitor.plugin.runner=<name>`, and each runner starts and removes only its own, so the two stands never stop each other's plugins. `reset` removes only its own stand's containers too.

Open `http://localhost:3000`. A letter with a code is a file in `.core-stand/outbox/`; its subject begins with the code.

To send the letters for real, through Yandex Cloud Postbox from `no-reply@maxitor.aoa.run`, put the Postbox key at `.private/postbox/postbox-key.json` of the main checkout and start with `MAXITOR_STAND_MAIL=postbox ./scripts/core-stand.sh up`.

## What you can try

- **Create an account**: "Create one", an email and a password of at least 10 characters, the code from the newest letter, the consent box, then register an organization. You land in its empty frame at `/w/<code>`.
- **Invite a second person**: Settings at the foot of the tree → Users → Invite, an email. The letter in `.core-stand/outbox/` names you and the organization and holds no link. In a private window create an account with that email — the code from its letter, the consent box — and you land on "You are invited": Accept opens the organization, and Settings → Users lists the new user as Active, invited by you. Invite the same email again: refused while the invitation is sent. The new person invites too, from the menu under their icon, without the administrator mark.
- **Who may invite**: Settings → Organization → Administrators only. The dialog names the invitations ordinary users sent; after the switch they are Withdrawn by the setting, and the second person's menu has no "Invite".
- **Block and the last administrator**: in Settings → Users open the second person's card: Block — their next page answers "No such organization"; Unblock. Your own card has Block and the mark dim: you are the last active administrator; appoint the second person, and your mark can go.
- **Sign out and in** from the icon's menu, with a wrong password and with the right one. You land where you stopped — the last page you had open — unless an invitation waits for you.
- **Reset the password** with "Forgot password?": the old password stops working, and a letter says it changed.
- **Someone else's organization**: `/w/orbita` answers "No such organization", like any address that does not exist.
- **Install a plugin**: Settings at the foot of the tree → Plugins → Marketplace → Notes → Install. Within seconds it is enabled and Notes is in the tree; before that the installer builds its frontend — the first time also the builder image, `The builder image of the core 4.7.0 built in 16.5 s`, then `The frontend of io.github.bystrovmaxim.notes 0.12.0 built for the core 4.7.0 as maxitor-plugin/notes_0_12_0-frontend:<sha12>-4.7.0` — and a page that does not compile fails the install with its TypeScript line. In `psql` the schema `notes_0_12_0` and the user `plg_notes_0_12_0` exist once, however many organizations install it. The first time the runner builds the backend's image, which takes a minute; then `docker ps` shows `maxitor-notes_0_12_0-backend` and `maxitor-notes_0_12_0-frontend`. When an image cannot be built, the stand's output has `The images of … could not be built:` with the error of the step that failed, such as pip's `ERROR: Could not find a version that satisfies the requirement …`, and the runner tries again in the next round.
- **Open its page in the frame**: add an item (`POST /p/notes/api/<code>/items` with `{"title": "Payments"}`), open Notes in the tree, the item, and Notes under it. The template's page opens in the right panel at `/w/<code>/notes/items/<item_id>`, with the writer filter at the top left and the choice of a list or a table in the bottom bar, both drawn by the page's shell. Switch them and press Back: one change per press. In the tree's head, up opens Notes; collapse folds the tree. Open `/p/notes/<code>/items/<item_id>` by itself: you are sent to its panel address.
- **The panel's test page**: as an administrator, `/w/<code>/core/panel-test` lays the core's own test page in the panel as a plugin's page is laid, a canvas at `/w/<code>/core/panel-test/canvas`, a drawing in the shell — layers with counts, filters, a layout choice and a button after the zoom, an action — at `/w/<code>/core/panel-test/drawing`, and a page without the shell under its red strip at `/w/<code>/core/panel-test/unframed`.
- **Call it through the gateway**: signed in, open `http://localhost:3000/p/notes/api/<code>/items/00000000-0000-4000-8000-000000000001/notes` — the template answers `{"notes":[],"bars":[]}`. Signed out the answer is `401`, with another organization's code `404`. `docker kill maxitor-notes_0_12_0-backend` — within a round the runner starts it again; disable Notes — its container goes, and the address answers `404`.
- **Disable and enable** it, and **add a private plugin** by a release's Package URL or by uploading a wheel.

Without a country database every address counts as Russia, so only email and password, Yandex ID and Mail.ru ID are offered. To see all six from a foreign address, give it a country database (DB-IP's IP to Country Lite or GeoLite2 Country, `.mmdb`): put it at `.private/geoip/country.mmdb` of the main checkout, which git never takes, or name it in `MAXITOR_GEOIP_DATABASE`. The providers' buttons sign in only with their applications' keys in `MAXITOR_<PROVIDER>_CLIENT_ID` and `MAXITOR_<PROVIDER>_CLIENT_SECRET`, and with `http://localhost:3000/api/v1/sign-in/<provider>/callback` allowed in each application.

## Check it in a browser

With the stand running:

```bash
node packages/maxitor/maxitor-core/web/scripts/check-core.mjs
```

The Plugins scenario opens the real format 3 Notes card and details. For two more views it supplies browser-only copies of the listing and detail responses with a missing or out-of-range `probe` requirement. It checks the refusal text and Install controls, removes the overrides and installs the unchanged template. The [backend exercise](../../specs/090-core-extensions/phase-6.md#compatibility) independently tests the server decisions with real installations.

It walks the scenarios above in Chromium and prints `OK` or `FAIL` for each. The invitation scenarios use a second browser context and check the letter's decoded text, acceptance, the invitation setting, blocking and unblocking, the last administrator and the phone's bottom sheet. The check waits for the one-letter-per-minute limit when it invites the same address into another organization. `MAXITOR_STAND_URL` points it at a second stand, and `MAXITOR_STAND_OUTBOX` selects that stand's outbox when it is in another checkout. With a version deployed, the isolation of its database user is checked by

```bash
MAXITOR_STAND_DSN=postgresql://maxitor_core:core-local@127.0.0.1:55432/maxitor MAXITOR_STAND_PLUGIN_ENV=.core-stand/plugins/notes_0_4_0/plugin.env uv run --extra dev pytest packages/maxitor/tools/plugin-installer/tests/test_stand.py
```

## Stop it

```bash
./scripts/core-stand.sh down
```

`./scripts/core-stand.sh reset` removes the database, its letters, its wheels and its environment files; the next `up` starts from nothing.

## Run a core extension

For extension work use the isolated driver below. The ordinary web stand above declares [event intake](../extensions/events/index.md) and has no default extension profile. The driver creates its own PostgreSQL 16 container, application container, deployment volume, random loopback port and two OS accounts. It exercises the backend. For an empty project, follow [Writing an extension](../extensions/tutorial/index.md) instead of using the reference wheels below.

### Build the target bundle

Use Bash in the repository root with the pinned AOA submodule, Python 3.12, uv and Docker. Keep the directory private. The initial build needs network access for images and locked dependencies.

```bash
uv sync --frozen --all-extras --all-packages
RUN_DIR="$(mktemp -d)"
HOST=packages/maxitor/maxitor-core/tests/extension_host/stand.py
.venv/bin/python "$HOST" prepare --root "$RUN_DIR"
CORE="$(cat "$RUN_DIR/core-version")"
export PATH="$RUN_DIR/host/bin:$PATH"
```

Look for `Clean visit` followed by the URL. The core process then stops. Preparation builds the ordinary Maxitor wheel and two isolated test builds. Each directory contains one core wheel, the exact local wheels for its dependencies and a separate `manifest.json`.

| Directory under `$RUN_DIR` | Use |
| --- | --- |
| `ordinary` | Ordinary Maxitor of the same version. No test socket. |
| `bundle` | Main test build with the private `probe-read.version` operation. |
| `approval/bundle` | Isolated approval test with an additional read. Keep its profiles separate. |
| `targets` | Historical passports for offline author checks only. |

The [builder](../../packages/maxitor/maxitor-core/tests/extension_host/build_host.py) exports `maxitor[core]` from the frozen workspace lock. The [Linux image](../../packages/maxitor/maxitor-core/tests/extension_host/Dockerfile) downloads matching binary wheels with hashes and includes the local SDK and both AOA wheels. The builder hashes the final bytes of every wheel before writing the manifest. Repeat the build for a different Python or target platform. A native reviewer can check a wheel without installing its Linux dependencies.

### Pin the build and grant one right

Run these commands on the newly prepared stand. Use the digest of the exact manifest and a separate digest of the extension wheel. On another host verify the builder's trusted digests before approving the files. The command below writes a separate operator profile alongside the generated examples.

```bash
sha256() {
  .venv/bin/python -c 'from pathlib import Path
import hashlib, sys
print(hashlib.sha256(Path(sys.argv[1]).read_bytes()).hexdigest())' "$1"
}
WHEEL=wheels/maxitor_extension_probe-1.0.0-py3-none-any.whl
MANIFEST="$(sha256 "$RUN_DIR/bundle/manifest.json")"
EXTENSION="$(sha256 "$RUN_DIR/$WHEEL")"
maxitor extension check "$RUN_DIR/$WHEEL" --core "$CORE" \
  --core-wheel "$RUN_DIR/bundle/maxitor-$CORE-py3-none-any.whl"
cat > "$RUN_DIR/operator.yaml" <<YAML
core:
  manifest: bundle/manifest.json
  sha256: "$MANIFEST"
extensions:
  - id: probe
    package: maxitor-extension-probe
    version: "1.0.0"
    wheel: $WHEEL
    sha256: "$EXTENSION"
    sockets:
      probe-read: [version]
    settings:
      MAXITOR_PROBE_LABEL: initial
      MAXITOR_PROBE_KEY: {file: private/initial}
YAML
```

Check `request probe-read.version` and compare the printed SHA-256 with `$EXTENSION`. The secret is a private file created by the driver. Profile paths are relative to the profile. Manifest wheel paths are relative to the manifest. Each profile lists the **whole installation**. Leaving out an existing extension fails setup.

### Select and verify a release

```bash
.venv/bin/python "$HOST" run --root "$RUN_DIR" -- maxitor setup --profile "$RUN_DIR/operator.yaml"
.venv/bin/python "$HOST" start --root "$RUN_DIR"
.venv/bin/python "$HOST" observe --root "$RUN_DIR"
.venv/bin/python "$HOST" rebuild --root "$RUN_DIR"
```

Setup alone creates the `ext_probe` login, its schema and an empty `extension_migrations` ledger. Startup applies `0001_observations.sql`, binds the extension and records activation. Expect the reported core version, one observation and one migration. Rebuild replaces the application container and temporarily hides the source bundle. Expect the same first observation, a second observation and still one migration.

The live selection is `/stand/deployment/current` inside Docker. The driver mirrors the public lock under `$RUN_DIR/deployment/current`. The following check compares both core digests, the version and the extension digest without opening a settings file.

```bash
.venv/bin/python - "$RUN_DIR" <<'PY'
from hashlib import sha256
from pathlib import Path
import json, sys, yaml

root = Path(sys.argv[1])
profile = yaml.safe_load((root / "operator.yaml").read_text())
path = root / profile["core"]["manifest"]
pin = json.loads(path.read_bytes())["core"]
lock = json.loads((root / "deployment/current/extensions.lock").read_bytes())
assert lock["core_version"] == pin["version"]
assert lock["core_manifest_sha256"] == profile["core"]["sha256"] == sha256(path.read_bytes()).hexdigest()
assert lock["core_wheel_sha256"] == pin["sha256"] == sha256((path.parent / pin["wheel"]).read_bytes()).hexdigest()
entry, = lock["extensions"]
wheel = profile["extensions"][0]
assert entry["id"] == "probe" and entry["version"] == wheel["version"]
assert entry["sha256"] == wheel["sha256"] == sha256((root / wheel["wheel"]).read_bytes()).hexdigest()
print("Verified", lock["core_version"], lock["generation"], entry["version"])
PY
```

`core.manifest sha256 mismatch` points to the raw manifest, including whitespace. A wheel mismatch names the distribution. A different build of `4.22.0` can have different sockets. Recover the approved bytes or review and pin a complete new bundle. Do not edit the lock or simply replace the expected digest with an unexplained one.

### Update and stop

Review the generated 1.1 profile before using it. It selects a new wheel, a new label and a new file reference while retaining the same core and `version` right.

```bash
cat "$RUN_DIR/probe-1.1.yaml"
maxitor extension check "$RUN_DIR/wheels/maxitor_extension_probe-1.1.0-py3-none-any.whl" --core "$CORE"
.venv/bin/python "$HOST" run --root "$RUN_DIR" -- maxitor setup --profile "$RUN_DIR/probe-1.1.yaml"
.venv/bin/python "$HOST" restart --root "$RUN_DIR"
.venv/bin/python "$HOST" observe --root "$RUN_DIR"
.venv/bin/python "$HOST" stop --root "$RUN_DIR"
```

The driver drains the old process before the new one migrates. Expect the same first UUID, three observations, two ledger entries and `label updated` on the latest row. Stop retains data for inspection. Protect the volume and run directory. Leave the ordinary stand and its database alone.

### Accounts and deployment files

For a service deployment, mount the **parent** of `MAXITOR_EXTENSIONS_DIR` at the same absolute path for the installer, plugin worker and serving core. Setup replaces the `current` link to select `releases/<generation>/extensions`. Keep its sibling `runtime/`, its `extensions.lock` and each extension's passport, wheel and private `<id>.env` together. Keep secrets outside image layers. The shell that runs setup receives `MAXITOR_INSTALLER_DSN`. Serving uses `MAXITOR_CORE_DSN` and must never inherit installer credentials.

The driver runs setup as `installer` with `MAXITOR_CORE_USER=serving`. Those accounts share a dedicated group. The trusted host launches the [private settings operation](../../packages/maxitor/maxitor-core/README.md#prepare-private-settings) as `serving` without a prompt. The process writes `probe.env` with mode `0600`. On update it verifies the prior login and carries forward only the generated role password. If the transfer fails, check the fixed launch permission, effective UID, directory traversal and database destination. Restore access and retry the complete profile. Avoid printing settings or relaxing permissions.

### Recover an extension deployment

| Observation | Operator action |
| --- | --- |
| Preparation failed before selection | Keep serving the previous generation. Correct the inputs and repeat setup. Retain protected preparation records and committed logins. |
| Setup lost its reply | Compare the selected lock with the approved generation and hashes. A fully published release can start without another setup. |
| Empty ledger after setup | Normal for a new schema. Start once to apply the first SQL file. |
| Missing ledger in an existing schema | Stop affected services. Recover the private schema, its data and ledger together from a consistent backup. Verify the matching role, grants and protected login. Never create a blank ledger or replay historical SQL. |
| Migration or binding failed | Drain old servers and workers. Preserve committed SQL and ledger entries. Fix the cause and retry a compatible release. A committed migration raises the minimum runnable version even if activation failed. |
| Enabled extension missing or downgrade refused | Restore a complete compatible generation at its original path. Never remove activation records to force readiness. |

The [core deployment reference](../../packages/maxitor/maxitor-core/README.md#extension-deployment-records) covers host permissions and coordinated restarts. Event delivery and its three sockets belong to [future work in #95](https://github.com/bystrovmaxim/gnomon/issues/95).
