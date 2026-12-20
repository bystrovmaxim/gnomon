# maxitor-plugin-installer

**The process that checks Maxitor plugin versions and deploys them.** It is the only holder of the password of the database role `maxitor_installer`, which may create a role and a schema; the core's web process, which faces the internet, never knows it.

```bash
pip install "maxitor[plugin-installer]"
MAXITOR_INSTALLER_DSN=postgresql://maxitor_installer:…@db/maxitor maxitor-plugin-installer run
```

## What it does

On start and then every minute it takes up its queue, running the actions of the core's domain `plugins` in itself — there is no HTTP route:

1. **A version in `draft`** is checked: its wheel downloaded (PyPI, a release on GitHub or GitLab — only those hosts, at most 50 MB within 60 seconds) or read from the wheel store, its `sha256` compared, its format 3, 4, 5 or 6 passport, `schema.yaml`, `navigation.yaml` and `foreign-keys.yaml` read — never run — and its core range checked; a passport of format 2, frontend sources without `package.json` and `package-lock.json` or with `node_modules`, `.next` or a built site, a passport with `roles` or a node asking for a role other than the core's `member` or `administrator` is rejected. It becomes `active`, or `rejected` with the reason; a download that fails stays `draft` and is tried again.
2. **A plugin in `installing`** is finished. First, with no lock held, its version's frontend is built for the running core version (`BuildFrontendAction`): its sources out of the wheel, the builder image `maxitor-plugin-builder:<core version>` made once on this host from the `maxitor` package, every `@maxitor/*` package replaced by the core's own, only packages on the core's npm list, fetched with `npm ci --ignore-scripts` and built by `next build` in a container with no network, as user 65534, into `maxitor-plugin/<schema>-frontend:<sha12>-<core version>`; the build is kept in `plugins.plugin_build`, `built` with its image or `failed` with the first error. A version with no built build is not deployed: the row goes `failed` with `the frontend could not be built for the core <version>: <error>`. The installer deploys the version once and enables it for the organization. For versions declaring a database, that transaction provisions the login `plg_<name>_<x>_<y>_<z>`, schema `<name>_<x>_<y>_<z>`, declared tables, histories, keys and grants. A failure leaves nothing built and the row `failed` with the reason. The installer writes the service key and any database credentials to `<runtime>/<schema>/plugin.env` (mode 0600). The core keeps the key's SHA-256. The runner [`maxitor-plugin-runner`](../plugin-runner/README.md) starts the version from there.

3. **The upgrade round** (`MoveFrontendGenerationAction`): every enabled version without a build for the running core version is built, one at a time, while the site keeps serving the builds of the core version in `plugins.frontend_generation`; once every one is built, the serving version moves to the running core in one transaction, and the runner restarts each frontend on its new image. A failed build holds the move and is built again an hour later.

The builds work in `MAXITOR_PLUGIN_BUILDS` (`.core-stand/builds` by default): the sources, npm's cache and the image's files of each version. Each row is claimed, so two installers never work on one row; a row a stopped installer left is taken up when one starts. A refused database connection is written as a critical event and tried again the next round. Every line is a typed event of the domain `plugins`.

## Optional dependencies

The installer records a format 6 release's [optional providers](../../../maxitor-plugin-sdk/README.md#checking-an-optional-plugin-dependency) separately from its required providers. It saves the declarations, navigation nodes and their initial history in the same transaction as the release. An optional declaration alone grants no subscription. The plugin can separately declare public event rules in its passport.

A plugin can be installed on its own. The core checks the provider's full passport ID, short name, version and approvals within the organization. If a provider is missing or incompatible, the plugin keeps its independent pages. Enabled required consumers block disabling the provider. An optional receiver also blocks a change that would strand accepted deliveries. Resolve the affected positions and request a [fresh review](../../../../docs/extensions/events/operations.md#before-disabling-a-source).

Before activation the installer compares both sides of each affected connection with the state at the start of the attempt. A disabled required provider can count as installed when the request enters the queue. It must be enabled for activation. If the selection or approval changed during the build, resolve the conflict and retry. A retry starts a new review period. The [approval view](../../maxitor-core/schema/plugins/README.md#optional-plugin-declarations) lets the installer check continuity without reading the underlying grants.

## Event subscribers and version changes

When a version declares a database and a subscription or journal, [deployment](../../maxitor-core/maxitor/core/plugins/actions/deploy_and_install_action.py) automatically adds the SDK receipt tables. A version without a database receives only its service key. Its deployment timestamp identifies readiness.

The [controlled handover](maxitor/plugin_installer/handover.py) operates on two prepared releases and one organization. It requires a private capability for the current writer. The installer waits for outstanding submissions to be confirmed, checks every pending input and verifies copied data before switching. This operation is separate from the ordinary install loop. The [exercise](../../../../specs/091-plugin-events/quickstart.md#phase-5-delivery-and-recovery) covers compatible fixture schemas, failure and recovery.

## Filling the marketplace

```bash
maxitor-plugin-installer add-version pkg:pypi/maxitor-notes@0.4.0 <sha256>   # a wheel on PyPI
maxitor-plugin-installer add-wheel dist/maxitor_notes-0.4.0-py3-none-any.whl  # a wheel at hand
```

Each adds a public version in `draft`; the next round checks it.

## Preparing core extensions

The administrator runs setup on a trusted POSIX host. Complete the ordinary
`maxitor-core migrate` first. Provide the installer database URL through the
host's secret configuration. The account must be `maxitor_installer`. Give it
the same schema names as the core if the deployment uses custom names.

### Host and accounts

Set `MAXITOR_EXTENSIONS_DIR` to the **link** that setup will manage, for example
`/srv/maxitor/deploy/current`. Its parent belongs to the operator. Keep group
and other write permissions off. The serving account needs traversal access
to this parent, the releases and their runtimes. Mount the whole parent so
readers see each change to the link.

Set `MAXITOR_CORE_USER` to the serving OS account. Omitting it uses the
operator's effective account. For separate unprivileged accounts, reserve the
core user's primary group for the two service accounts and include the operator
in it. Setup temporarily grants that group access to create the candidate's
private directories. Only the core account owns those directories and can read
the resulting `0600` files.

Install the host interpreter and packages in a trusted location accessible to
both accounts. Configure noninteractive sudo for the fixed invocation of that
interpreter with `-I -m maxitor.core.extensions.prepare_settings`, the absolute
selection link, core UID and the fixed database endpoint. Restrict the rule to
that account, executable and arguments. A privileged launcher can instead drop
to the serving UID and group directly. Only the private pipe carries the
validated settings. The helper receives the database host, port and database
name. Keep installer credentials out of the serving environment.

### Release files

Prepare a local wheel bundle for the same Python and platform. Include one
`maxitor` wheel and exactly the direct and transitive dependencies of
`maxitor[core]`, including the SDK and both AOA wheels. The JSON manifest has
`format` equal to 1, a `core` record and a `dependencies` array. Each record
requires a normalized package name, exact version, relative wheel path and
lowercase SHA-256 of the wheel bytes. Place the manifest inside the bundle.
The [manifest and profile examples](../../../../specs/090-core-extensions/contracts/files.md#complete-profile)
show the fields used by setup. The bundle and profile must live outside the
generated deployment.

For a new installation with a prepared bundle and no extensions, create the
profile beside the `bundle` directory. Run the following commands from the
directory containing that bundle.

```bash
export MAXITOR_EXTENSIONS_DIR=/srv/maxitor/deploy/current
export MAXITOR_CORE_USER=maxitor
digest=$(shasum -a 256 bundle/manifest.json | cut -d ' ' -f 1)
printf 'core:\n  manifest: bundle/manifest.json\n  sha256: "%s"\nextensions: []\n' "$digest" > release.yaml
maxitor setup --profile release.yaml
```

To add an extension, list its ID, package, version, local wheel, SHA-256,
approved sockets and settings. Use `{}` for a connection with no read rights.
For each secret give exactly one reference, such as `{env: PROBE_KEY}` or
`{file: private/probe-key}`. Keep secret files private to the operator.
Profile paths are relative to the profile. Wheel paths inside the manifest are
relative to the manifest. Setup checks the approved bytes again after building
the runtime. Only additional dependencies of the extensions can require index
access. They must be available as compatible wheels under the core pins.

### Selection and recovery

Success reports the generation, core version, manifest and wheel fingerprints
and the selected extensions. The new login and schema are named `ext_<id>`.
The installer owns the empty `extension_migrations` ledger. Setup runs no SQL
from extension wheels. The command does not start a server or write an
activation record.

An update includes every previously selected or activated identity. Resolve
the new settings and approve each newly requested right. Setup checks the old
database login under the serving account and carries forward only that login's
password. It builds a new runtime and replaces the selection link atomically.

If an update stops, keep the link, all releases and the protected `.prepared`
directory intact. Correct the cause and retry the complete profile. A role
committed before a link change requires its matching preparation record,
credentials, grants and ledger. Restore missing evidence from a trusted backup.
A warning after a confirmed selection means the new generation is selected.
Inspect the reported cleanup or directory sync failure before removing any
files. Never remove a generation still in use.

### Protecting installed plugins

Run `maxitor-core migrate` through `plugins/0010_plugin_extension_requirements.sql`
before using this installer. Give the worker and the core the same stable
`MAXITOR_EXTENSIONS_DIR` link. They follow the link again when a plugin changes
state. Keep the link and the public lock readable throughout a release change.

Setup checks all organizations before building and again under the exclusive
deployment lock. Each enabled or disabled installation contributes the requirements
of its installed version. The operator sees all conflicts, including the
organization ID, plugin version, required range and proposed release. Disabling
a plugin keeps it installed. A newer marketplace offer leaves this check unchanged.

A queued install or retry stays in `installing` during setup. After the frontend
build the worker takes the shared transaction lock, claims the row and checks the
active and selected releases again. This also applies when another organization
already deployed the version. A conflict changes the pending row to `failed`
before provisioning. The organization sees the reason and can retry once both
releases fit. Failed, removed and merely offered versions never block setup.

## Settings

| Variable | What it is |
|---|---|
| `MAXITOR_EXTENSIONS_DIR` | Stable selection link for setup and the worker on installations with extensions. |
| `MAXITOR_CORE_USER` | OS account for private settings. Defaults to the effective account running setup. |
| `MAXITOR_INSTALLER_DSN` | The database, connected to as `maxitor_installer`. Required. |
| `MAXITOR_WHEEL_STORE` | The directory of wheels, kept by `sha256`; shared with the core. |
| `MAXITOR_PLUGIN_RUNTIME` | Where each deployed version's environment file is written. |
| `MAXITOR_WHEEL_MAX_BYTES`, `MAXITOR_WHEEL_TIMEOUT_SECONDS` | A wheel's size and download time limits: 50 MB and 60 s. |
| `MAXITOR_INSTALLER_PERIOD_SECONDS` | How often it takes up its queue: 60 s. |
| `MAXITOR_SCHEMA_ORGANIZATION`, `MAXITOR_SCHEMA_PLUGINS`, `MAXITOR_SCHEMA_EXTENSIONS` | The schemas' names when they are not the logical ones. |

The roles `maxitor_installer` and `maxitor_plugin` are created once by the administrator's [`bootstrap.sql`](../../maxitor-core/maxitor/core/bootstrap.sql). Running it all locally: [Run Maxitor core locally](../../../../docs/how-to/run-the-core-locally.md).
