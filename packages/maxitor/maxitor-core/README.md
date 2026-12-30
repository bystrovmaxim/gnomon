# Maxitor core

Plugin authors can look up the [Core API reference](../../../docs/plugins/core-api.md) and [Core and plugin responsibilities](../../../docs/plugins/responsibilities.md). The frame hosts the shared notification stack for system events and `useNotify()` requests from mounted panels.

Maxitor's own core: people sign in, register organizations and land in an organization's frame, an organization's administrator installs plugins into it, and every plugin's pages open in that frame. It has its own PostgreSQL database, a backend of AOA actions, a plugin installer and a Next.js application.

| Part | Where | What it does |
|---|---|---|
| The database | `maxitor/core/bootstrap.sql`, `maxitor/core/migrations/` | Three schemas owned by the role `maxitor_core`: `platform` (accounts, their ways in, one-time codes), `organization` (organizations, their users, boundaries) and `plugins` (the marketplace and the plugins of each organization). Every table except the codes and the attempts keeps its history in a `*_versions` table; a password's hash never enters it. Each deployed plugin version has a schema and a database user of its own. |
| The backend | `maxitor/core/` | Every address is an AOA action declared by the `FastApiAdapter` chain. Mail, the country of an IP and each sign-in provider are typed gateways, passed to each call. Every step writes a typed event. |
| The plugins | `maxitor/core/plugins/` | The domain `plugins`: its actions, storage and typed events. The installer [`maxitor-plugin-installer`](../tools/plugin-installer/README.md) runs its checking and deploying actions in a process of its own; the runner [`maxitor-plugin-runner`](../tools/plugin-runner/README.md) keeps every enabled version running in Docker containers of its own. The gateway's decision (`POST /api/v1/gateway/pass`), the exchange for a dependency, the service token and the JWKS (`GET /api/v1/jwks`) are actions too; plugin tokens are signed with the Ed25519 key `MAXITOR_GATEWAY_KEY_FILE`. |
| The application | `web/` | The pages of the mockups [072](../../../specs/072-maxitor-core/mockup/index.html) and [073](../../../specs/073-plugin-marketplace/mockup/index.html), for desktop and phone. Its server keeps the session in the HttpOnly cookie `__Host-maxitor_session`; the page's scripts never see a token. Its `proxy.ts` is the gateway: `/p/<name>/**` goes to a plugin's container once the core's action lets it pass, with a plugin token in place of the core's cookies. |

## Design system

Open the [local catalog](http://localhost:3000/design-system) without signing in. The account menu under your avatar also offers **Design system** on the organization chooser, the registration page and in the workspace. The examples run on sample data. See the [Maxitor design system](../../../docs/design-system/README.md) for live controls, source files and the [screen review procedure](../../../docs/design-system/review.md).

## Signing in

- **By email and password.** The email is the login, confirmed by a six-digit code. A code lives ten minutes and five wrong tries, and one address gets one letter a minute and ten an hour. After ten wrong passwords in fifteen minutes the address is locked for the rest of the window. A wrong password and an unknown address get the same answer.
- **With Yandex ID or Mail.ru ID** — from anywhere.
- **With Google, GitHub or Facebook** — only from outside Russia. The country comes from the request's IP; an unknown IP counts as Russia. The rule is checked when signing in starts and again when the provider sends the person back, also for an account that already has the provider.

A new person ticks the consent box before the account exists. A session lasts eight hours and is renewed while the person is active, up to 30 days after signing in; changing the password stops older sessions from renewing. An account registers at most ten organizations. After signing in, Maxitor opens where the person stopped — the organization and the page the account had open last, at Now — unless an invitation waits for them.

The addresses and their answers are in [contracts/actions.md](../../../specs/072-maxitor-core/contracts/actions.md).

## Users and invitations

An organization is entered by an invitation only ([spec 086](../../../specs/086-sign-in-and-invitation/spec.md)):

- **An invitation** is an entity of its own in the schema `organization`, versioned under the organization's lock: the email, who sent it, whether it makes an administrator, and its state — Sent, then Accepted, Declined, Withdrawn or Expired. Its letter names the inviter and the organization and holds no link. One email gets at most one letter a minute and ten an hour; one inviter sends at most thirty invitations an hour, one organization a hundred a day; an invitation waits `MAXITOR_INVITATION_DAYS` days, 14 by default. An email that is an active or blocked user's, or has an invitation still sent, is refused.
- **Accepting.** The invited person signs in with the invited email — or creates an account with it — and sees the invitation on the screen of choosing an organization (`/w`), above the organizations; only an account whose confirmed email is the invitation's sees it. Accepting makes an active user named as the account, an administrator when the invitation says so. An organization and an account give one user, and a user is never removed.
- **Who may invite** is the organization's setting in Settings → Organization: **any user**, as at registration, or **administrators only**. An administrator invites from Settings → Users, with the mark "Organization administrator"; an ordinary user from the menu under their icon, without it. The server checks the setting and the mark on every invitation. Switching to administrators only withdraws, at that moment, every invitation still sent by an ordinary user.
- **Settings → Users** (`/w/<code>/core/settings/users`) lists the users and the invitations for the organization's administrators: a user is blocked, unblocked or made an administrator from their card, by the user's lifecycle — Active, Blocked —, and an invitation's letter is sent again or the invitation withdrawn. The organization always keeps at least one active administrator; two administrators acting at once are ordered by the organization's lock. A blocked user is a stranger from their next request: the organization's addresses and the gateway read the user's state every time, and the gateway's next token for a plugin carries the role as it is.

The declared lifecycle also contains the terminal `removed` state, with an edge from `blocked`, because AOA validates that a final state is reachable. No application action takes that edge, no removal route exists, and the user's card offers only blocking and unblocking. One organization and one account keep the same user and history for good.

The addresses are in [spec 086's contracts](../../../specs/086-sign-in-and-invitation/contracts/actions.md).

## Plugins

An organization's administrator finds them in Settings at the foot of the organization's tree → Plugins (`/w/<code>/core/settings/plugins`): the installed plugins and the marketplace, one search over both, the details of a plugin, installing, disabling and enabling, and adding a private plugin by a release's Package URL and `sha256` or by uploading its wheel. The page only asks; the installer checks versions and deploys them every minute. Nobody else sees Settings: its address answers 404.

A plugin without a database receives its service key without a version schema, database login or DSN. A plugin using Maxitor storage declares its tables in `schema.yaml`, and the installer builds each version once — the schema `<name>_<x>_<y>_<z>`, the user `plg_<name>_<x>_<y>_<z>`, the tables with their version tables, the rights. The user sees nothing but its schema and reaches the core through five functions of the schema `organization`. Every line the domain writes is a typed event. The concept is in [plugins](../../../docs/plugins/concept.md); the addresses in [contracts/actions.md](../../../specs/073-plugin-marketplace/contracts/actions.md).

### Permanently remove a plugin

In the current organization open **Settings → Plugins → Installed → Details** and review removal. Check the organization, package and data boundary. Disable preserves the installation for later use. Drop applies to a failed installation. Permanent removal applies to an enabled or disabled installation and erases its managed records across all verified releases, including drafts and revisions. Backups and external records stay with their owners.

Resolve required dependencies, protected links and deliveries owed to continuing recipients before reviewing again. The administrator types the exact declared name in a private, live tab. Acceptance immediately closes access. The installer verifies and deletes batches, resumes interrupted work and records completion once. After a lost response, refresh the installation by ID. Unknown progress means a count could not be verified. Even zero can still mean verification is running. History retains the requester and completion time. A new copy starts with empty managed data and a new identity.

See the [administration API](../../../docs/plugins/core-api.md#remove-one-installation) for requests, errors, late acknowledgements and history fields. Configure the [private inspection channel and worker](../tools/plugin-installer/README.md#pair-the-core-and-installer) before offering removal.

### Optional connections in a workspace

Maxitor reads the enabled releases in one organization, resolves each direct dependency and shows the pages the current person can open. When a parent or a required item key disappears, its attached pages disappear with it. A compatible provider can still serve an authorized API call. Standalone pages remain in place. Restoring the parent restores the declared branch.

The shell checks a direct link as the signed-in member. Opening a page from a plugin also requires the current tab, its accepted source and a permitted destination. The core checks each item on its current list, including later pages, then verifies that the tab and permissions still match. A past moment never restores access to an unreadable item. See [gateway and page access](../../../docs/plugins/core-api.md#gateway) and [the SDK example](../../maxitor-plugin-sdk/README.md#checking-a-live-connection).

In **Settings → Plugins**, open **Details**. **Optional plugins** lists the providers this plugin can use. **Optional for** shows the plugins that can use it. The administrator can see why a connection or an individual page is unavailable. The list and details responses carry these connections in `optional_dependencies`. Required dependencies keep their existing fields.

Before install, retry, enable or disable, the shell sends `code`, `passport_id` and `operation` to `POST /api/v1/plugins/preview`. The preview identifies the release and shows the effect on connections and pages. When a change affects an optional connection, confirm it from the same tab with the returned `review`. A stale confirmation returns HTTP 409. Fetch a fresh preview and let the administrator review the new effects. A separate approval, such as access to the organization journal, still requires its own consent.

### Extension requirements in Settings

The organization list at `GET /api/v1/organizations/{code}/plugins` and details
at `/{passport_id}` under that list expose `extension_requirements` for the
offered or installed version. The list is empty for a format 3 plugin. A format
4 requirement can appear even before the extension exists.

```json
{"extension":"probe","version":">=1.0,<2","installed_version":null,"status":"extension_missing"}
```

The other statuses are `compatible` and `extension_range`. A version must fit
the active deployment and the selected deployment awaiting restart. The core
checks both during install, retry and enable. On conflict HTTP 409 identifies
the extension, range, observed version and inventory. A conflict with the
selected release has `retryable: true`. No queue entry changes on refusal.
A listing reads the active versions in one batch and takes no deployment lock.

## The frame

Every page of an organization lives in one frame at `/w/<code>/...`, and only the core draws it ([the plugin concept, section 7](../../../docs/plugins/concept.md)):

- **The tree** on the left is the core's `maxitor/core/navigation.yaml` and the nodes of every plugin enabled in the organization. A version's nodes are read when the version is checked and kept in `plugins.plugin_node`; installing or enabling a plugin builds the organization's tree with it and refuses it with `navigation` when it would not hold. A list node's records load when its parent opens, from the plugin's own action through the gateway, at the panel's moment, in parts of 50.
- **The top row** holds the organization and its switch, the crumbs of the sections entered, the time scale's pill, the people on the current page, and the person's icon in their colour.
- **The time scale** is the pill on the right of the top row and the card hanging from it: one moment for the whole screen, written to the address as `at`, kept to the minute — to the second when the scale is zoomed below a minute —, never later than "now". The open page sets the scale up through its history — bars of its changes, points of its milestones with their cards, its legend —, and the card's switch offers what the page offers: One, Diff, Side by side. In a comparison the core lays out the panels, tells each page its context, relays Track between them and shows the page's counts on the pill ([the plugin concept, section 7.9](../../../docs/plugins/concept.md); [using it](../../../docs/how-to/use-the-time-scale.md)).
- **The right panel** hosts core pages at `/w/<code>/core/...` and plugin pages in a transparent frame at `/p/<name>/<code>/...` using the [`@maxitor/panel`](../../maxitor-panel/README.md) protocol. The address restores the page, moment, filters and choices. The [workspace background](../../../docs/design-system/placement.md) shows through until a canvas covers it. Each region’s dots move and scale with its own camera.
- **The tree's head** has collapse, which folds the tree to one button for this visit, and Back, which steps out of the deepest section entered through the address and is gone at the root.

At the root, entry icons such as Notes and Settings align with the right edge of the collapse icon. Empty branch gutters are omitted only in root rows; actual expansion controls and the indentation inside entered sections keep their space. The phone drawer uses the same icon column. The standalone root states in specs 072 and 085 follow this alignment. Entering the first root section keeps its icon and title at the same coordinates as they become the level heading; Back restores the same row. The tree controls reserve their height even when the phone root has no Back button, and the entered heading keeps the phone row's font size.
- **Nothing over the panel.** A page's controls are its own: it gives them to the shell of [`@maxitor/panel`](../../maxitor-panel/README.md), which draws them in the same places for every plugin. The frame refuses a page's change of the core's names (`at`, `mode`, `from`, `_…`) and of a path parameter, and marks a page that does not render the shell with a red strip on the local stand.
- **"Now"**: the frame asks `GET /api/v1/organizations/{code}/watermark` every 2 seconds, draws it on the scale, and tells a page without a moment when it moved. A plugin's change moves it too.

Everything the frame draws takes its colours and sizes from [`@maxitor/tokens`](../../maxitor-tokens/README.md); `web/scripts/check-tokens.mjs` refuses a colour code or a size number in the frame and `@maxitor/panel`.

### People on the page

Select a person’s circle to open their card. Choose **Follow** to visit their active page, filters and history. Use **+N** to find a person who does not fit in the row. A follower’s name appears in a single notice that remains until dismissed. Only participants in the same group see one another’s pointers.

The shell offers to save or discard an unsaved edit before joining. The participating tab becomes read-only. If the leader opens a restricted section, that tab stays on the last permitted page and resumes automatically on the leader’s return. **Stop** restores ordinary permissions at the current location. An independent tab can still edit with the same login.

The [Notes to Users walkthrough](../../../docs/plugins/tutorial/12-presence-and-following.md) exercises both tabs against the same action. See the [write contract](../../../specs/088-presence-following/contracts/access.md) for the protected actions and the [plugin API](../../../docs/plugins/core-api.md#follow-support-and-record-access) for page and record authorization.

Each person on the same organization page appears once. Your own circle appears in the people row while someone follows you. Focusing another tab moves their circle to that tab's page. Changing filters or the time scale keeps the same roster. When their last tab disconnects, the circle shows “Reconnecting” for up to 15 seconds. A remaining connected tab takes over immediately.

The frame opens one authenticated, same-origin WebSocket per tab. Configure `MAXITOR_PRESENCE_CONNECTIONS` on the single core process to set its socket limit. The default admission limit is 2,048. A single process on the recorded stand sustained 1,000 connected tabs, including ten moving pointers, for ten minutes. See the [load results and configuration](../../../specs/088-presence-following/verification.md). When the limit is full, ordinary page actions remain available and the frame retries automatically. The transport and its access checks are described in the [presence contract](../../../specs/088-presence-following/contracts/presence.md).

Choose **Take lead** while following to lead the entire group. On a phone, tap **Following** to open the action. Every participant then follows the new leader directly. The previous leader sees a notice and can take the lead again after three seconds. The action is available when the leader's page supports private draft recovery.

Refreshing the tab with F5 keeps Follow active if it reconnects within 15 seconds. The viewer resumes at the leader's current authorized view. Refreshing both tabs works too. Opening a copy of the page leaves that copy independent. After Stop, refreshing does not start Follow again.

The frame preserves the scene origin and zoom across different window sizes. The Users table and search keep their distance from the layer tabs during a resize. While following, pan or zoom to explore the page independently. The target in the leader’s colour appears at the right end of the zoom row. Click it to return to the leader’s latest view. Filters and historical navigation continue to follow. The same button serves both comparison panes. It restores each pane after a filter change, including when an older panel reports the new view through its card state.

If you try to change sections while following, the frame names the leader and explains why this tab stays on their page. Choose **Keep following** to stay or **Stop following** to navigate independently. You can also open a link in another tab.

The frame shows the leader's selected record, expanded branches and legends. Each person sees only records they can read. A primary press draws two short rings at that point. When you stop following, your own tree and selection are still there.

The group pointer stays visible over table edges, controls and dialog fields. A pointer outside the current viewport appears at its edge. The frame renews a stationary position every four seconds. Clear a marker on leave or lost access and expire an unrefreshed sample after ten seconds.

Shared cards carry an anchor and kind for a comparison pane. The core checks the record for both people before delivery. Each viewer’s bottom-toolbar switch controls their own cards. A plugin may answer the authenticated `GET /p/{owner}/api/{organization}/follow-anchor` read with `{"readable": true}` for an authorized page, anchor and moment.

The frame shares panel windows through the existing presence socket. A server advertising `windows: 1` accepts the measured window stack alongside permitted control values. The panel package owns capture and passive rendering. The core checks the active tab, pane, current page and record permissions. Old peers keep the control-only view. With `focus_scroll: 1` a controlled dialog can also display an active field’s scroll offset without moving focus or changing the viewer’s draft. The [verification notes](../../../specs/088-presence-following/verification.md#window-layout-v1-13-december-2026) cover two-browser geometry, privacy and image comparisons.

## The core's passport

`maxitor/core/maxitor-core.yaml` names the formats of a plugin's files the core reads (passports 3, 4 and 5, `schema.yaml` 1, navigation 3 and 4, foreign keys 1) and the major version of `maxitor-plugin-sdk` it is built with. `GET /api/v1/core/passport` answers it with the version of the `maxitor` package. `maxitor plugin check <path> --core <version>` (`pip install "maxitor[plugins]"`) checks a plugin against it.

Both `maxitor plugin check` and `maxitor extension check` use the installed build when its version matches `--core`. An explicit `--core-wheel` wins even at that same version. To target another version, supply its wheel. Without the argument a different version exits 2. A missing or mismatched file exits 1. For example, the [format 3 Notes check](../../../docs/plugins/compatibility.md#check-another-build) passes against the 4.21.1 wheel, while that build refuses plugin format 4. The older build needs no socket catalog for reviewing plugins. Use the installed version for `maxitor plugin build`.

## Organization event intake and delivery

The optional [events extension](../../maxitor-extension-events/README.md) connects through `events-accept.accept`. When the approved package is active, the SDK exchanges a service key for a writer credential and submits typed events to `POST /api/v1/events/accept`. The core checks the release and organization. The extension records the decision and all matching copies in its private PostgreSQL schema. The supervised `maxitor-core worker events` process calls `POST /api/v1/events/delivery-token` with its own identity before sending each copy. Web signs for the active recipient, release, organization, path and generation. The [recording guide](../../../docs/extensions/events/index.md) explains retries, visibility and failure before commit.

### Process settings and restart

The [4.23.0 catalog](maxitor/core/extension-sockets.yaml) reserves `events-accept`, `core-reads` and `worker` for `events`. The older 4.22.0 production catalog was empty. On a plain installation omit event keys and the delivery worker. For an active selection follow [the process settings](../../../docs/extensions/events/setup.md#process-credentials), start web first and supervise `maxitor-core worker events` separately. Set `MAXITOR_EVENTS_DRAIN_TIMEOUT_SECONDS` in the installer to change its 60-second handover timeout. Restart all selected processes together after an update. Verify the active passport and inspect the [first unresolved position](../../../docs/extensions/events/operations.md) after recovery.

## Extension deployment records

Run `maxitor-core migrate` before the first [extension setup](../tools/plugin-installer/README.md#preparing-core-extensions).
The [platform registry](schema/platform/README.md) holds releases that completed
activation across all organizations. Its [installer view](schema/plugins/README.md)
exposes the extension key, distribution, version, digest and generation. The
installer uses this view to detect omissions even when the deployment link is
missing. A selection by itself creates no activation record.

Each new extension has an [empty migration ledger](schema/extensions/README.md)
under its own restricted PostgreSQL login. Keep `MAXITOR_INSTALLER_DSN` out of the
serving process. Setup uses a short-lived operation running under the core OS
account to prepare the protected files.

### Prepare a release bundle

Use a build environment matching the serving Python, platform and architecture. For the worked example, run the [stand preparation](../../../docs/how-to/run-the-core-locally.md#build-the-target-bundle) from the checkout. Its `prepare` operation performs all three steps below and produces `$RUN_DIR/bundle/manifest.json`. Use that test build only on the isolated stand.

1. Build the selected Maxitor wheel, `maxitor-plugin-sdk` and the two pinned AOA packages with `uv build --wheel`. Keep the checkout's ordinary wheel separate from the two test variants.
2. Export the resolved set with `uv export --frozen --package maxitor --extra core --no-dev --no-emit-local`. On the target platform, use `python -m pip download --require-hashes --only-binary=:all: --no-deps -r requirements.txt -d bundle` on that export. Include the local wheels. Require exactly one wheel per direct and transitive dependency of `maxitor[core]`.
3. Use the [release builder's `manifest` function](tests/extension_host/build_host.py) to record `format: 1`, `core` and `dependencies` as JSON. Each record holds a normalized `package`, exact `version`, relative `wheel` path and lowercase `sha256` of the finished wheel. Hash the raw manifest last. Distribute its trusted fingerprint separately from the files.

The following example uses the stand's reference wheel and generated private file. Start in `$RUN_DIR`. Verify both hashes against the approved artifacts before writing the operator profile. Maxitor ships no default profile.

```bash
manifest=$(shasum -a 256 bundle/manifest.json | cut -d ' ' -f 1)
wheel=wheels/maxitor_extension_probe-1.0.0-py3-none-any.whl
extension=$(shasum -a 256 "$wheel" | cut -d ' ' -f 1)
cat > operator.yaml <<YAML
core:
  manifest: bundle/manifest.json
  sha256: "$manifest"
extensions:
  - id: probe
    package: maxitor-extension-probe
    version: "1.0.0"
    wheel: $wheel
    sha256: "$extension"
    sockets:
      probe-read: [version]
    settings:
      MAXITOR_PROBE_LABEL: initial
      MAXITOR_PROBE_KEY: {file: private/initial}
YAML
```

The profile must include every previously selected or activated ID. To add an extension, review the new package and add its complete entry. To update it, keep the ID and distribution, change the release, wheel and digest, then review settings and rights again. A requested right absent from the profile fails setup. A changed wheel under the same version also fails. The [author tutorial](../../../docs/extensions/tutorial/index.md) builds both releases from scratch.

### Prepare private settings

On a trusted POSIX host install `maxitor[plugin-installer]` for setup. Run `maxitor-core migrate` under the core database account first. Provision the installer service with `MAXITOR_INSTALLER_DSN` for `maxitor_installer`, an explicit host and database, and any custom schema names. Never pass its credentials to the web service. Keep all release inputs outside the deployment parent.

On the installer host, with the service environment loaded, select a release using these three commands. On the isolated stand use the [driver's setup wrapper](../../../docs/how-to/run-the-core-locally.md#select-and-verify-a-release) instead.

```bash
export MAXITOR_EXTENSIONS_DIR=/srv/maxitor/deploy/current
export MAXITOR_CORE_USER=maxitor
maxitor setup --profile operator.yaml
```

The installer owns the deployment parent. Allow the serving account to traverse it and deny group and world writes. With distinct unprivileged users, include the installer in the serving user's dedicated primary group. Setup grants temporary candidate directory access through this group. Give the installer a noninteractive `sudo` rule restricted to the serving user and the exact [host command](../tools/plugin-installer/maxitor/plugin_installer/extensions/settings.py). Use the trusted host interpreter, `-I -m maxitor.core.extensions.prepare_settings`, absolute link, numeric serving UID and fixed host, port and database JSON. See the [stand's validated rule](tests/extension_host/runner.py) for a working example. Never grant an unrestricted Python command or run this operation from the candidate environment.

The installer resolves an operator-owned private file or an environment reference. A private pipe transfers validated settings. The serving account writes `<id>.env` with mode `0600`, including the generated `MAXITOR_EXTENSION_DB_PASSWORD`. On upgrade the helper checks the old login, retains only that password and applies the new settings. If setup reports a private settings or login refusal, check the exact launch rule, UID, file ownership, parent traversal and database endpoint. Correct the cause and retry. Keep the old generation and protected preparation records intact. Never print private files or password verifiers.

### Verify the selected build

Mount the entire deployment parent at the same absolute path for all readers, including the plugin installer worker. Point them at the same `MAXITOR_EXTENSIONS_DIR`. Only setup writes this layout.

```text
current -> releases/<generation>/extensions
releases/<generation>/
  runtime/
  extensions/
    extensions.lock
    probe/
      maxitor-extension.yaml
      maxitor_extension_probe-1.0.0-py3-none-any.whl
      probe.env
```

Open `current/extensions.lock` as JSON. Match `generation` to the link, `core_manifest_sha256` to the approved manifest and `core_wheel_sha256` to both `core.sha256` **inside the manifest** and the hash of the actual core wheel. The profile's `core.sha256` instead pins the **manifest**. Match each extension's version, filename, digest and approved sockets. The lock contains no settings. A manifest mismatch can come from a single changed byte. A wheel mismatch can mean a different build at the same version. Restore verified files or review the new release. The [executable comparison](../../../docs/how-to/run-the-core-locally.md#select-and-verify-a-release) checks these pins.

For a rebuild, preserve the complete prepared generation at the original absolute path and mount its private files from protected storage. The input wheel directory is unnecessary at startup. A copied deployment must retain its matching database and OS ownership. Back up the selection, protected settings and database together.

## Starting core extensions

Use the same absolute selection link on the installer and serving hosts. Start
the command as the OS user that owns the private settings. Supply the usual core
database URL, session secret and signing key through the service configuration.
Remove installer credentials from that configuration.

```bash
export MAXITOR_EXTENSIONS_DIR=/srv/maxitor/deploy/current
maxitor-core serve --host 127.0.0.1 --port 8020
```

The launcher resolves the link to a single release and starts its interpreter in
isolated mode before importing the server. The process keeps that absolute
runtime path for its lifetime. Switching the link later leaves its lazy imports
in the same release. The ordinary `maxitor-core migrate` command remains
independent of the selection.

Before serving requests the core takes the deployment lock. It rechecks the
link, reads previously enabled identities and verifies the running build,
installed packages, wheel fingerprints, settings, socket grants and private
ledgers. An unconfigured deployment is valid only when the enabled inventory is
empty. A configured link must point to a complete deployment even when its
extension list is empty. The core ignores unrelated installed entry points.

After the whole set passes, the core imports the declared entry points. It builds
a separate action machine, applies pending SQL and enters the bindings in
identifier order. The deployment lock is released before the server accepts
requests. Shutdown and a failed startup release bindings in reverse order.
Before the first import the core checks the proposed releases against enabled
and disabled plugins across every organization. After the last binding succeeds,
one transaction publishes the full selection in `platform.enabled_extensions`
and its history. Restarting the same generation leaves both tables unchanged.
Each identity keeps its UUID across upgrades. A failed binding or write leaves
the previous activation visible. Restore a missing deployment from a trusted
copy and respect the version floor recorded by any committed migrations.

### Binding an extension

Export an asynchronous context manager named by the wheel's `maxitor.extensions`
entry point. It receives a `Binding` with its approved sockets and declared
settings. The following example is for a host that offers the version read.

```python
from contextlib import asynccontextmanager

from maxitor.core.extension_api import Binding


@asynccontextmanager
async def bind(binding: Binding):
    version = await binding.sockets["probe-read"].read_version()
    if not version.version:
        raise ValueError("the core returned an empty version")
    yield
```

For a private database operation, decorate the context manager with
`@resource_action(RecordObservationAction)` above `@asynccontextmanager`.
Import the decorator from `maxitor.core.extension_api`. Define the action and its
single declared PostgreSQL storage class inside the extension package. Call
`await binding.resource(params)` with that action's parameter model. The host
opens and closes the extension storage for the call using its private pool.
An action can request a declared setting such as `env.MAXITOR_PROBE_LABEL`
through `@context_requires`. Secret settings arrive as `SecretStr`. The host
keeps the role password out of the binding and context.

### Recovering from a failed start

Drain older servers and workers before advancing the schema. Each SQL file runs
in its own transaction with its ledger entry. Keep filenames and bytes of
committed migrations unchanged. Append new files in lexical order. Leave
transaction boundaries to the runner. A missing ledger requires recovery
from a trusted backup. Neither startup nor repeat setup recreates it.

An **empty** ledger is normal just after provisioning. A **missing** table in an existing schema blocks both operations. Stop the affected services and restore the private schema, its data and its ledger together from a consistent backup. Verify role ownership, the matching login and the compatible release before restarting. Never infer applied SQL from the table names.

Before publication the preceding generation stays selected. If provisioning already committed, retry with the matching protected preparation record. After a lost publication reply, inspect the lock first. A complete new selection can start directly. Drain all old processes before the first new migration. A missing previously enabled ID requires restoring the complete compatible deployment.

If the second file fails, the first remains committed. Correct the cause and
start again with a compatible release. A binding failure also leaves committed
migrations in place. A refusal such as `requested 1.0.0 below release floor 1.1.0`
means the schema has already advanced. Restore a compatible deployment and
retry. Restoring an older link alone cannot reverse database changes.

### Event delivery

Use the [events profile](../../../docs/extensions/events/index.md#approve-the-extension) for the selected wheel, all three sockets and seven values. After web startup, [run the worker](../../../docs/extensions/events/index.md#run-delivery) as a separately supervised service. The worker verifies the deployed schema and core generation. A changed selection requires a restart.

### Review and diagnose delivery

[Settings → Plugins](../../../docs/extensions/events/index.md#review-incoming-access) shows each subscription and current match. In a writable tab an administrator approves the Event Log digest and access to all supplied fields from current and future enabled plugins. Core events provide metadata only. The [activation check](maxitor/core/migrations/plugins/0012_journal_approval.sql) requires a live grant. Withdrawal ends access before the core invalidates organization tabs. The journal backend can [recheck a proof](maxitor/core/plugins/actions/check_journal_action.py) on every request.

Set `MAXITOR_EVENTS_OPERATOR_ACCOUNTS` to a comma-separated list of account UUIDs for the [read-only operator page](../../../docs/extensions/events/index.md#diagnose-a-writer). An empty list disables this entry. A person acting as operator cannot skip an event. The organization administrator can [stop further delivery attempts](../../../docs/extensions/events/index.md#resolve-one-failed-delivery) in Plugins after confirming the exact failed head.

## Running it

`pip install "maxitor[core]"` installs the backend. Run `maxitor-core migrate` as `maxitor_core` to update the database and `maxitor-core serve` to start the backend. In a checkout, use `./scripts/core-stand.sh events` to prepare the events extension and offer Notes and Event Log in the [local marketplace](../../../docs/how-to/run-the-core-locally.md). Subsequent starts can reuse that setup with `./scripts/core-stand.sh up`.

| Variable | What it is |
|---|---|
| `MAXITOR_SESSION_SECRET` | The key the sessions are signed with. Required. |
| `MAXITOR_EXTENSIONS_DIR` | Optional selection link for prepared extensions. Keep its parent visible across release changes. |
| `MAXITOR_CORE_DSN` | The database, connected to as `maxitor_core`. |
| `MAXITOR_PUBLIC_URL` | The address people open; providers send them back to `<it>/api/v1/sign-in/<provider>/callback`. |
| `MAXITOR_GEOIP_DATABASE` | A country database in the MaxMind format (`.mmdb`): GeoLite2 Country or DB-IP Lite. Without it every address counts as Russia. |
| `MAXITOR_POSTBOX_KEY_FILE` or `MAXITOR_POSTBOX_KEY_ID` and `MAXITOR_POSTBOX_SECRET` | The Yandex Cloud Postbox key the letters are sent with. |
| `MAXITOR_MAIL_OUTBOX` | A folder the letters are written to as `.eml` files instead of being sent. |
| `MAXITOR_MAIL_FROM` | The sender, `Maxitor <no-reply@maxitor.aoa.run>` by default. |
| `MAXITOR_<PROVIDER>_CLIENT_ID`, `MAXITOR_<PROVIDER>_CLIENT_SECRET` | Each provider's application: `GOOGLE`, `GITHUB`, `FACEBOOK`, `YANDEX`, `MAILRU`. A provider without them is not offered. |
| `MAXITOR_POLICY_VERSION` | The version of the privacy policy a person accepts; raising it asks everyone again. |
| `MAXITOR_INVITATION_DAYS` | How many days an invitation waits to be accepted before it expires; 14 by default. |
| `MAXITOR_WHEEL_STORE` | The directory of plugin wheels, kept by `sha256`; shared with the installer. |
| `MAXITOR_WHEEL_MAX_BYTES` | The largest wheel an administrator may upload, 50 MB by default. |
| `MAXITOR_SCHEMA_PLATFORM`, `MAXITOR_SCHEMA_ORGANIZATION`, `MAXITOR_SCHEMA_PLUGINS` | The schemas' names when they are not the logical ones. |
| `MAXITOR_CORE_API` | For the application: the backend's inner address, `http://127.0.0.1:8020` by default. |

The organization header starts following a person. Group pointers use the same authenticated socket, the selected leader tab and each follower’s participating tab. Another tab of the same person can edit independently and receives no group positions. The core checks current record access for historical views as well. [Wire contract](../../../specs/088-presence-following/contracts/presence.md) · [Benchmarks](../../../specs/088-presence-following/verification.md)
