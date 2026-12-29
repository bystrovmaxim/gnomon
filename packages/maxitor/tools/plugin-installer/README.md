# maxitor-plugin-installer

**The installer checks plugin versions, deploys them and finishes removals accepted by the core.** Give only the installer the `maxitor_installer` database credential through `MAXITOR_INSTALLER_DSN` in its private service environment. The web process keeps its own database role and needs no access to plugin tables.

```bash
pip install "maxitor[plugin-installer]==4.28.0"
maxitor-plugin-installer run
```

## What it does

On start and then every minute it takes up its queue, running the actions of the core's domain `plugins` in itself — there is no HTTP route:

1. **A version in `draft`** is read from the wheel store or downloaded from PyPI, GitHub or GitLab with a limit of 50 MB in 60 seconds. The installer checks `sha256`, the core range and the format 3, 4, 5, 6 or 7 passport. It reads `schema.yaml`, `navigation.yaml` and `foreign-keys.yaml` as data. It rejects format 2, frontend sources missing `package.json` or `package-lock.json`, bundled `node_modules`, `.next` or a built site, custom `roles` and navigation roles outside `member` or `administrator`. A reviewed version becomes `active` or `rejected` with a reason. A failed download stays `draft` for retry.
2. **A plugin in `installing`** is finished. First, with no lock held, its version's frontend is built for the running core version (`BuildFrontendAction`): its sources out of the wheel, the builder image `maxitor-plugin-builder:<core version>` made once on this host from the `maxitor` package, every `@maxitor/*` package replaced by the core's own, only packages on the core's npm list, fetched with `npm ci --ignore-scripts` and built by `next build` in a container with no network, as user 65534, into `maxitor-plugin/<schema>-frontend:<sha12>-<core version>`; the build is kept in `plugins.plugin_build`, `built` with its image or `failed` with the first error. A version with no built build is not deployed: the row goes `failed` with `the frontend could not be built for the core <version>: <error>`. The installer deploys the version once and enables it for the organization. For versions declaring a database, that transaction provisions the login `plg_<name>_<x>_<y>_<z>`, schema `<name>_<x>_<y>_<z>`, declared tables, histories, keys and grants. A failure leaves nothing built and the row `failed` with the reason. The installer writes the service key and any database credentials to `<runtime>/<schema>/plugin.env` (mode 0600). The core keeps the key's SHA-256. The runner [`maxitor-plugin-runner`](../plugin-runner/README.md) starts the version from there.

3. **The upgrade round** (`MoveFrontendGenerationAction`): every enabled version without a build for the running core version is built, one at a time, while the site keeps serving the builds of the core version in `plugins.frontend_generation`; once every one is built, the serving version moves to the running core in one transaction, and the runner restarts each frontend on its new image. A failed build holds the move and is built again an hour later.

The builds use `MAXITOR_PLUGIN_BUILDS` (`.core-stand/builds` by default) for the sources, npm cache and image files of each version. Each installer claims a row before working on it. A new process picks up work left by a stopped installer. The ordinary loop reports a refused database connection as a critical event and retries the next round. [Removal](#removing-an-organization-plugin) runs on its own schedule.

## Optional dependencies

For formats 6 and 7 the installer records the release's [optional providers](../../../maxitor-plugin-sdk/README.md#checking-an-optional-plugin-dependency) separately from its required providers. It saves the declarations, navigation nodes and their initial history in the same transaction as the release. An optional declaration alone grants no subscription. The plugin can separately declare public event rules in its passport.

A plugin can be installed on its own. The core checks the provider's full passport ID, short name, version and approvals within the organization. If a provider is missing or incompatible, the plugin keeps its independent pages. Enabled required consumers block disabling the provider. An optional receiver also blocks a change that would strand accepted deliveries. Resolve the affected positions and request a [fresh review](../../../../docs/extensions/events/operations.md#before-disabling-a-source).

Before activation the installer compares both sides of each affected connection with the state at the start of the attempt. A disabled required provider can count as installed when the request enters the queue. It must be enabled for activation. If the selection or approval changed during the build, resolve the conflict and retry. A retry starts a new review period. The [approval view](../../maxitor-core/schema/plugins/README.md#optional-plugin-declarations) lets the installer check continuity without reading the underlying grants.

## Removing an organization plugin

An administrator reviews one installation in **Settings → Plugins → Installed → Details**. Review changes nothing. The core ends access when it accepts the confirmation. That decision is permanent even if the reply `{"state":"removing"}` is lost. The installer erases that organization's managed records across all verified releases, including drafts, revisions, event receipts and reference records. Other organizations can keep using the same deployment. Shared dictionaries, schemas, logins, marketplace packages, core history and backups remain. The plugin owner handles data in external stores.

### Pair the core and installer

1. Deploy Maxitor 4.28.0 with installer 1.11.0 and SDK 2.5.0. Run `maxitor-core migrate` through [0016_plugin_removal.sql](../../maxitor-core/maxitor/core/migrations/plugins/0016_plugin_removal.sql). Match the database, schema names, wheel store and extension selection in both services. Keep the exact reviewed wheels, including older versions.
2. Set `MAXITOR_REMOVAL_SOCKET` in both services to the same private Unix socket, for example `/run/maxitor/removal/inspect.sock`. The [listener](maxitor/plugin_installer/removal_inspection.py) requires a real owner-only directory (`0700`), creates the socket (`0600`) and allows one listener per address. On Linux and macOS both ends verify the same effective OS user ID. Isolate service files and environments so the core cannot read the installer credentials or deployment secrets. Never mount this socket in plugin containers.
3. Start the installer and core. The first successful discovery scan enables the worker readiness check. The core asks for a read-only review and progress over the socket. Confirmation can also request admission holds for separate reference stores. The socket accepts no deletion command. Without a working connection, new reviews cannot authorize removal. The installer can still finish previously accepted work.

If review returns `storage_unavailable`, check the processes, socket path, owner and permissions. For `storage_unverified`, check installation history, reviewed wheel digests, deployed roles, tables, keys and indexes for every copy. For `removal_unavailable`, check discovery, affected reference participants and the reviewed wheels' `maxitor.installation_writes` declarations. Each writer must check the original installation in its write transaction. An older copy lacking that protection can prevent removal even after an upgrade. Never edit a wheel or its declaration to bypass this check. Once the cause is resolved, request a new review.

### Track and recover one installation

Use the [organization plugin list](../../../../docs/plugins/core-api.md) at `GET /api/v1/organizations/{code}/plugins`. Find the original `installation_id` in `installed` or `removed`. If it is already `removing` or `removed`, do not submit again.

| What you see | What to check |
|---|---|
| `removal.remaining_records` is a number | It counts physical rows across all accepted copies. A live row and its revisions count separately. Zero while `removing` still awaits final verification. |
| `remaining_records` is `null` | A complete count was unavailable. Check the socket and database, then refresh. Work may still be advancing. |
| `removal.resumed` is true | A worker took over an interrupted run. Verify the original `requested_by` and `requested_at` remain unchanged. |
| `removed` with `removal.completed_at` | The final transaction verified all copies empty. Expect one historical entry for that installation. A reinstall gets a new identity and starts with empty managed data. |

Two [workers](maxitor/plugin_installer/loop.py) share a queue scanned at startup and every 60 seconds, independently of builds. One PostgreSQL session claims each organization and plugin pair. A competing worker skips a busy pair. Each transaction deletes a bounded batch from one table. The pause follows the commit, with the organization lock released.

After an interruption restore connectivity and restart the installer if stopped. A lost session rolls back its open batch. The next owner checks the original installation and every accepted layout again, then continues from the rows left. Restarting the core alone leaves a healthy worker running. In installation history, expect one `RemovePluginAction`, one `RemovalPickup`, a `RemovalTakeover` for each actual resumption and one `CompletePluginRemovalAction`. A missing event notification is not grounds to repeat a removal.

If work stays in `removing`, look for `Removal discovery unavailable` or `Removal stopped until the next scan` in installer logs. Compare the deployment with the original release and storage evidence. Restore missing artifacts from a trusted source. If ownership or layout remains uncertain, leave the installation inaccessible and escalate with the installation ID and operation times. Never alter history, erase rows by hand or force completion. There is no public execute, resume or cancel command.

### Separate reference stores

A host using separate reference stores must supply a trusted [ReferenceBackend](maxitor/plugin_installer/reference_backend.py) for each affected release. Keep its private deployment directory persistent, including `plugin.env` and any `.removal-<operation>.json` records. After a lost reply or restart, [recovery](maxitor/plugin_installer/removal_reference_holds.py) checks the registry decision, release, installation, operation and hold epoch before reopening eligible survivors. Leave ambiguous holds in place and recover the missing evidence. The [reservation repair API](#disablement-and-repair) cannot release a maintenance hold.

## Protected reference maintenance

Maxitor 4.28.0, installer 1.11.0, runner 1.4.9 and SDK 2.5.0 support [format 7 references](../../../../docs/plugins/protected-references.md). The installer validates the wheel, its declared database schema and its owner and consumer declarations. It builds the SDK tables for those roles when deploying a version. Each organization gets its own admission. A new consumer needs no migration in an owner that already provides the target type.

The ordinary loop installs reviewed releases. A handover of populated data or a restore needs private host bindings. The host must keep affected writers under control throughout these steps. The public installer CLI does not accept arbitrary database inventories or a force-release option.

### Move or adopt a populated installation

1. Identify the organization, installation, exact releases, digests, database identities and roles. Include affected peers and outstanding work, even when a participant is disabled. Review the target contracts and permissions in both directions. Keep the active release selected until verification succeeds.
2. Prepare the new schema and a [ReferenceBackend](maxitor/plugin_installer/reference_backend.py) per release. Bind it to that release's own trusted `plugin.env` and login. Supply the target's domain inventory callback when adopting existing data. It must read public targets and actual consumer slots under the requested operation and epoch. [Notes](../../../maxitor-plugin-template/src/maxitor_notes/actions/inventory_published_notes_action.py) reads published records only.
3. Use [reference_transfer](maxitor/plugin_installer/handover.py) as the `references` capability on the private `HandoverController` for `ControlledHandoverAction`. For a legacy source lacking admission, supply `drain_legacy`, `still_drained` and `finish`. Stop affected writers and prove they remain stopped through the inventory. For participants with admission, a hold waits for running transactions, blocks new destructive work and gives the maintenance operation its own epoch. Unrelated pairs continue.
4. Preserve target and source lifetimes, slots, versions, active and historical generations, decisions, outstanding operations and release steps. The staged target must account for pre-existing uses from authoritative domain data and peer inventories. The host inspects the prior and staged stores through their own credentials. Refuse a mismatched role, digest, epoch or inventory, a missing peer or an incompatible rollback. Keep the installation isolated if safe rollback cannot be established.
5. Recheck the selection, admission and existing event handover conditions before switching. Resume only after successful verification. Confirm that the consumer can open an existing link and that an attempted deletion is still refused. Use the same review for a rollback.

### Restore from backup

Keep a trusted `ReferenceInventory` checkpoint outside the database being restored. Isolate writers before restoring the affected data. Construct a [ReferenceRestore](../../maxitor-core/maxitor/core/plugins/reference_restore.py) with the organization UUID, installation UUID, operation UUID and previous checkpoint. Pass that capability to the private installer entry point. [recover_references](maxitor/plugin_installer/process.py) runs before the ordinary loop. It checks the restored participant and required peer inventories under their held epochs. A missing checkpoint, incomplete history, changed identity or mismatched peer keeps the restore on hold. Recover the missing evidence and rerun the controlled procedure. Never delete protection rows to make a restore pass.

[The stand](../../maxitor-core/tests/events_host/reference_maintenance.py) exercises backfill and recovery using reviewed releases. The [storage guide](../../../../docs/plugins/versioned-storage.md#database-placement-and-recovery) describes single and split database measurements. Separate database provisioning there is private to the stand. Keep the event extension installed when a plugin requires it.

### Disablement and repair

Disablement preserves data and pending work. A required enabled consumer can block disabling its provider. An optional consumer can keep its independent features while disconnected. [Removal](#removing-an-organization-plugin) also checks disabled participants. Resolve live uses through the owning application, let pending releases settle and obtain fresh inventory before reviewing again.

For a single stuck reservation use the [scoped inspection and repair API](../../../../docs/plugins/core-api.md#inspect-and-repair-a-reservation). Grant `MAXITOR_REFERENCE_OPERATORS` on the core for the specific organization, administrator and operations. Retry an exhausted step or redeliver the original consumer's proven cancellation. Keep protection in place when the evidence is missing, stale or still live. The installer has no authority to infer cancellation from elapsed time.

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

Run `maxitor-core migrate` through `plugins/0016_plugin_removal.sql`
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
| `MAXITOR_INSTALLER_PERIOD_SECONDS` | Ordinary install and build polling interval. Defaults to 60 seconds. Removal discovery runs on a separate 60-second timer. |
| `MAXITOR_REMOVAL_SOCKET` | Private socket shared with the core. Unset by default. See [pairing](#pair-the-core-and-installer). |
| `MAXITOR_REMOVAL_BATCH_SIZE` | Maximum physical records deleted per transaction from one table. Positive integer, default `1000`. |
| `MAXITOR_REMOVAL_PAUSE_MS` | Delay after a nonempty committed batch. Nonnegative integer in milliseconds, default `50`. Set `0` for no delay. |
| `MAXITOR_SCHEMA_ORGANIZATION`, `MAXITOR_SCHEMA_PLUGINS`, `MAXITOR_SCHEMA_EXTENSIONS` | The schemas' names when they are not the logical ones. |

The roles `maxitor_installer` and `maxitor_plugin` are created once by the administrator's [`bootstrap.sql`](../../maxitor-core/maxitor/core/bootstrap.sql). Running it all locally: [Run Maxitor core locally](../../../../docs/how-to/run-the-core-locally.md).
