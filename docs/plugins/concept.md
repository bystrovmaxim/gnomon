# Maxitor plugins: passport, database, site, and how to write your own

What a Maxitor plugin is, what it is made of, how it is installed, where its data lies, how it becomes part of one site with the core, and the rules it is written by. This is about **Maxitor** plugins — independent applications on top of the Maxitor core — not about extensions of the AOA framework.

This concept includes planned commands. See the [Core API reference](core-api.md) for the available SDK, gateway and panel contracts, [Core and plugin responsibilities](responsibilities.md) for the boundary, and [versioned storage](versioned-storage.md) for the data model.

In short: a plugin is a Python package (pip or a ready wheel) that carries a passport, its own AOA backend and the sources of its own Next.js frontend, which the core builds with its own `@maxitor/panel`. The core's installer installs it: reads the passport, checks the dependencies and that there is no cycle, and deploys each version once. Each version gets its own service key. If the plugin declares database storage, the installer also creates a schema, login and the tables from `schema.yaml`. Then the plugin joins the site. A plugin carries no SQL and no migrations. A person sees one site with one sign-in: the core's gateway accepts the session and passes each plugin a short signed token meant for it alone. The frame of the screen — the tree on the left, the row at the top and the right panel — belongs to the core: a plugin adds its nodes to the tree by a YAML declaration and gets the right panel when its node is open. The address identifies the page, public controls and historical moment. The frame uses it for Back, links and following. Editor contents stay with their author.

## Vocabulary

| Word | Meaning |
|---|---|
| **core** | Maxitor without plugins: sign-in, users, organizations, the frame, organization presence, the gateway, the installer, the plugin registry; its `id` is `maxitor`, its version is the version of the `maxitor` package; its data is the schemas `platform` and `organization` |
| **core passport** | the file `maxitor-core.yaml` in the `maxitor` package: the core's version and the formats of a plugin's files it reads |
| **core contract** | everything a plugin relies on in the core: tree nodes, the panel and presence protocols, the shell and its controls, style tokens, the sign-in token, the core's functions for time, watermark and membership |
| **plugin** | a package that installs into the core and adds data, actions and pages |
| **passport** | the file `maxitor-plugin.yaml` in a plugin's package: who it is and what it needs |
| **installer** | the `maxitor-plugin-installer` process that checks and deploys releases, verifies storage and carries out accepted removals |
| **installer role** | the database role `maxitor_installer`, whose password only the installer's process holds |
| **installation** | one organization’s use of a plugin, identified by a UUID that survives upgrades. Reinstalling creates a new UUID. |
| **version user** | the database role `plg_<name>_<x>_<y>_<z>` of one deployed version, used by the plugin alone |
| **gateway** | the site's entrance: it takes every request and hands it to the core or a plugin |
| **frame** | what is always on screen: the navigation tree on the left, the core's row at the top, the right panel; only the core draws it |
| **tree** | the navigation tree on the left; built from the `navigation.yaml` files of the core and the plugins |
| **attachment node** | a node of the core's or a dependency's tree under which a plugin places its nodes |
| **list node** | a node that multiplies by records at run time: one instance per record of its source, such as one per item of the template `notes` |
| **tree builder** | the part of the installer that builds the tree and checks the attachments |
| **right panel** | the grey field with dots on the right; a plugin's page opens in it |
| **canvas** | `<MaxitorCanvas>`: one field for all of Maxitor with moving, zooming and a camera; a plugin puts only its content into it |
| **shell** | `PanelPage` of `@maxitor/panel`, the root of every page: it draws the page's controls from what the page gives it, in the same places for every plugin |
| **controls** | the filters, the layer pills, the bottom bar and the page's actions; a page gives them to the shell when it opens, and each is an address parameter |
| **reserved names** | the address parameters that belong to the core — `at`, `mode`, `from` and every name starting with `_`; a page may not change them |
| **organization** | the area inside which data lives and changes are ordered; a person may belong to several; it is the first segment of every panel address and is checked by membership on every request. A person becomes its user by registering it or by accepting its invitation; a user is active or blocked, and only an active user is a member; the declared terminal removed state has no application action |
| **panel address** | the page's address in the browser's address bar: `/w/<organization>/<owner>/<path>?<parameters>`; the only source of the panel's state |
| **presence** | the header shows the people whose active tab is on this page in this organization |
| **following group** | a leader and everyone connected to that person by direct or indirect Follow links |

## 1. What a plugin is

A plugin has a backend and a frontend. Declare its schema if it needs tables.

- **backend** — an AOA service: actions and the resource of its database, guarded by the core's roles; runs in a Docker container of its own;
- **frontend** — a Next.js site with its own `basePath`, whose pages are shown in the frame's right panel; runs in a Docker container of its own;
- **database schema** — a PostgreSQL schema of its own per version in the core's shared database, built by the core from the plugin's `schema.yaml` by the rules of versioned storage; a plugin that keeps no state has none (section 5).

A plugin depends on the core and may also require other plugins or core extensions. It calls other plugins through the gateway. It never imports their code or reads their schemas. So plugins are installed, upgraded and removed one by one.

Separate containers are not a convenience but a condition of isolation. If all plugins lived in one Python process — or as processes of one operating-system user — any of them would read the database passwords of all the others, from memory or from their files, and separate database roles would mean nothing. Each version runs in containers of its own, as an unprivileged user, with its own network and only its own environment file.

## When plugins exchange events

A receiver names the core or a direct plugin in `events.receives`. For example, an observer can work alone and also count new items when Notes is installed. It declares Notes as an optional plugin in [passport 6](compatibility.md#optional-event-subscriptions) and subscribes to `ItemAddedEvent` on `business` at `info`. The dependency by itself grants no subscription. The core verifies the public offer and receiver input before enabling that rule in each organization.

Every name in one list must fit the same provider release. Separate rules can activate independently. A named input sees only the public fields it understands. An `events: any` input can also receive newly offered event types and fields within its channel and level filters. Review the [matching rules](../extensions/events/plugins.md#choose-the-recipients) before installing.

Each matching combination has an inclusive start. The core compares the original writing time with that start, even for a delayed submission. A compatible change preserves continuous access. After a gap only events written during the new period qualify. Reconnecting never imports history.

The [organization journal](../extensions/events/journal.md) is a separate, administrator-approved subscriber. A new writer does not require rebuilding Event Log. Plugins choose the business fields they emit. Their names and values remain separate from the verified source identity. The core contributes metadata alone. The author must keep private content out of the event, including events outside ordinary offers.

## Core extensions and sockets

Choose a plugin for an organization feature. An audit log, for example, can store the organization's records and show them on a page. A shared file store can do the same for files. Only the platform administrator can add an extension to the installation. Its code runs in the core process, so review the code and its dependencies before approving a fingerprint. Private database roles and import checks help catch mistakes. They do not sandbox trusted Python code.

| Decision | Plugin | Core extension |
| --- | --- | --- |
| Who selects it | An organization administrator chooses a marketplace or private version. | The platform administrator prepares one complete profile for every organization. |
| Where it runs | Its own backend and frontend containers, reached through the gateway. | Inside the core for a short binding. A background socket requires a separate supervised process. |
| Who owns the data | Maxitor builds the plugin version's schema from its declaration. | The extension applies its numbered SQL in `ext_<id>` under its own login. The core tracks migrations in that same schema. |
| How it connects | Public APIs and authorized dependencies. | A named socket, limited by the core, requested by the passport and approved in the profile. |

### Socket list

Maxitor 4.28.0 declares three sockets reserved for the events extension. An administrator must install and approve the independent extension before the service can confirm events.

| Build | Socket | Consumer and scope |
| --- | --- | --- |
| Main test host | `probe-read` | Only `probe`, capacity 1. The `version` right returns one string via `read_version()`. |
| Separate approval test | `probe-read` | Same consumer and capacity. A second right, `sdk`, enables a separate read only after approval and restart. |
| Maxitor 4.28.0 | `events-accept` | Only `events`, capacity 1. The `accept` right connects the [authenticated event intake](../extensions/events/index.md) to the extension's private PostgreSQL resource. The host inspects receipts and pending work with `inspect`. A private `skip` resolves one failed position. The `report` right accepts authenticated [writer reports](../extensions/events/index.md#diagnose-a-writer). |
| Maxitor 4.28.0 | `core-reads` | Only `events`, capacity 1. The private `version-events` and `enabled-plugins` reads supply scoped contracts and installation periods. |
| Maxitor 4.28.0 | `worker` | Only `events`, capacity 1. The `deliver` right enables [ordered delivery](../extensions/events/index.md#run-delivery) through the separately supervised worker. |

In the [author walkthrough](../extensions/tutorial/index.md), both `maxitor-extension.yaml` and the profile entry for `probe` say `sockets: {probe-read: [version]}`. With `probe-read: {}` the administrator would grant a connection only, so setup refuses this wheel. A plugin dependency cannot grant or inherit a socket right. Follow [Making a socket in the core](../extensions/making-a-socket.md) to propose a new operation.

```mermaid
flowchart LR
    Admin["Platform administrator"] -->|"complete profile"| Setup["maxitor setup"]
    Setup -->|"selects the deployment"| Core["Maxitor core"]
    Plugin["Organization plugin"] -.->|"requires probe >=1.0,<2"| Check["Admission check"]
    Check -->|"reads active and selected releases"| Core
    Plugin --> Own[("Plugin version schema")]
    Core -->|"probe-read · version · capacity 1"| Probe["probe.bind"]
    Probe -->|"ext_probe login"| Data[("ext_probe.observations")]
    Core -->|"applies probe SQL as ext_probe"| Ledger[("ext_probe.extension_migrations")]
```

## 2. The passport

The passport is YAML, because a person reads it in review and the installer reads it before installing. The file `maxitor-plugin.yaml` lies at the root of the Python package and travels in the wheel. The installer finds it by the entry point `maxitor.plugins` in the wheel's `entry_points.txt` — without unpacking or installing the package.

```yaml
passport: 3                          # the format of the passport
id: io.github.acme.notes             # the global id, never changes
name: notes                          # the name in an installation: each version's schema and user, the path
title: Notes
description: >
  Notes on the plugin's own items: who wrote what, when, and what changed.
version: 1.2.0

requires:
  maxitor: ">=4.0,<5"                # the core versions it works with
  node: ">=22"

dependencies:
  - id: io.github.acme.tags
    version: ">=2.1,<3"
    source:
      pip: acme-maxitor-tags         # a package on PyPI or an inner index
  - id: io.github.acme.people
    version: ">=1.4,<2"
    source:
      wheel: https://github.com/acme/maxitor-people/releases/download/v1.4.0/acme_maxitor_people-1.4.0-py3-none-any.whl
      sha256: 3f5a0c...e91

backend:
  app: acme_notes.app:create_app     # the AOA application factory

frontend:
  source: acme_notes/web             # the frontend's sources with package.json and package-lock.json; the core builds them
  navigation: acme_notes/navigation.yaml   # the plugin's nodes in the tree (section 7)

database:
  schema: acme_notes/schema.yaml     # the plugin's tables; the core builds them
  foreign_keys: acme_notes/foreign-keys.yaml
```

| Field | Rule |
|---|---|
| `id` | reverse domain notation, `^[a-z0-9-]+(\.[a-z0-9-]+)+$`; the author's domain makes it unique; never changes in the plugin's life |
| `name` | `^[a-z][a-z0-9_]{1,30}$`, does not start with `pg_`, not on the reserved list (`core`, `public`, `information_schema`, `maxitor`, `api`, `p`, `w`, `auth`, `static`, `admin`, `root`); unique in an installation; it starts each version's schema `<name>_<x>_<y>_<z>` and user `plg_<name>_<x>_<y>_<z>` and is the path `/p/<name>`; does not change after the first release |
| `title`, `description` | for people: the page of plugins, the installation plan |
| `version` | strictly `x.y.z` (SemVer); equal to the version in the package's `pyproject.toml` |
| `requires.maxitor` | the range of core versions — an edge to the node `maxitor` of the dependency graph (section 3.1) |
| `references` | Format 7 declares public target types and protected uses of direct dependencies. A target belongs to one installation and organization. |
| `dependencies` | Required plugins have an `id`, a `version` range and a `source`. A wheel source requires `sha256`. Format 4 adds extension requirements and format 6 adds optional plugins. |
| `frontend.source` | the folder of the frontend's sources in the wheel: `package.json`, `package-lock.json` and the pages, without `node_modules`, `.next` or a built site (section 4.1) |
| `frontend.navigation` | the file with the plugin's tree nodes, how each opens and their pages: the tree only (navigation format 4) |
| `history.compare` | optional: the comparisons its pages can draw beside one moment, out of `diff` and `side_by_side`; without it every page offers one moment only (section 7.9) |

Why both `id` and `name`. `id` is unique in the world and stands in other plugins' dependencies. `name` is short and fits a schema name; two authors may both call a plugin `notes`, and then only one of them gets into one installation — the installer refuses the second and names the conflict.

Version ranges are written as pip writes them (`>=2.1,<3`, `~=2.1`), and what "breaking" means is defined the same for the core and for plugins (section 3.4).

Each passport format has a closed schema. Format 3 carries the frontend sources. Format 4 adds [requirements on core extensions](compatibility.md#requiring-a-core-extension). Format 5 adds [offers, subscriptions and the protected journal](../../packages/maxitor-plugin-sdk/README.md#checking-event-subscriptions). Format 6 adds [optional plugin dependencies](compatibility.md#optional-plugin-dependencies) and supports [optional event subscriptions](compatibility.md#optional-event-subscriptions) from Maxitor 4.26. Format 7 adds [protected references](protected-references.md) in Maxitor 4.27. The owner checks deletion locally even if a consumer has stopped. Formats 1 and 2 of the plugin passport are retired.

## 3. The core, dependencies and compatibility

### 3.1. The core is a node of the graph too

The core has the identifier `maxitor`. Its format 2 passport in `maxitor-core.yaml` declares the formats it reads, the SDK it uses, the SDK majors its plugins may use and its public event offers. The public response at `GET /api/v1/core/passport` includes the distribution version.

```yaml
passport: 2
id: maxitor
version: 4.28.0
reads:
  plugin-passport: [3, 4, 5, 6, 7]
  plugin-schema: [1]
  navigation: [3, 4]
  foreign-keys: [1]
sdk: 2
plugin_sdk_majors: [1, 2]
events:
  sends:
    - event: InvitationAcceptedEvent
      channels: [business]
      levels: [info]
      organization_field: organization_id
```

The core is always present. A plugin declares its compatible range in `requires.maxitor`. An extension declares its own range in `core`. A plugin and an extension have separate identities even if their names coincide.

### 3.2. Dependencies live in the passport only

In `pyproject.toml` a plugin lists its Python libraries, never other plugins. Otherwise pip would install plugins itself, bypassing the installer's checks, and incompatible library versions of two plugins would break each other in one environment.

Every edge of the graph is **an identifier and a version range**, as a pip requirement is:

| Edge | Where it is written | Against which version |
|---|---|---|
| plugin → core | `requires.maxitor` | the core's version |
| plugin → required plugin | `id`, `version` and `source` | the selected release of that plugin |
| plugin → optional plugin | `id`, `name`, `version` and `optional: true` in format 6 | the enabled release in the same organization, when present |
| plugin → extension | `dependencies[].extension` and `version` in formats 4–6 | the active release and any selected update |
| plugin → Python SDK | `maxitor-plugin-sdk>=2.2,<3` for the format 6 example | the SDK version in the plugin's environment |
| plugin → frontend SDK | `@maxitor/panel` in `package.json` | none: the core builds every frontend with its own copy, so the page reports the core's library in `panel.ready` whatever `package.json` names |
| plugin → Node | `requires.node` | the Node version on the server |

A range is read by the rules of PEP 440 by one library — `packaging.specifiers`, the one pip uses. Nothing parses ranges by hand.

**Each plugin uses its own SDK.** The plugin chooses one major from `plugin_sdk_majors`. Formats 3 and 4 allow SDK 1 or 2 on this core. Formats 5, 6 and 7 require SDK 2. Protected references require `maxitor-plugin-sdk>=2.4,<3`. For [guarded writes](#guarding-writes), use `maxitor-plugin-sdk>=2.5,<3` with `requires.maxitor` set to `>=4.28,<5`. The plugin must also satisfy `requires.maxitor` and every file format check.

### 3.3. One compatibility check

The [SDK](../../packages/maxitor-plugin-sdk/README.md#deciding-compatibility) checks file formats, the core range, SDK major, unique versions and dependencies. Only plugin edges participate in cycle detection. Every refusal names the parties to the conflict.

An extension belongs to the installation. An organization's plugin can require a release of it. The requirement cannot add a route, grant a service token, request setup or prevent an unrelated plugin from being disabled.

The Marketplace keeps a valid offer visible while an extension is absent. The organization sees the active version in Settings. The installer checks both active and selected releases before finishing an install. Setup evaluates every organization's installed version, including disabled plugins. An immediate conflict returns HTTP 409 and leaves the organization unchanged. A queued install reserves no version. If the final check finds a conflict it records `failed` before provisioning. Only `enabled` and `disabled` versions block setup. See [admission and retry](compatibility.md#read-the-result-in-settings).

For example, a plugin requiring `probe >=1.0,<2` can run with 1.1.0. A proposed 2.0.0 release conflicts with that plugin. The platform administrator can identify the affected organization and plugin version from the setup report.

### 3.4. What "breaking" means

The major version grows when anything others rely on changes incompatibly. For the core that is its **contract**:

| Part of the contract | Breaking (major) | Compatible (minor) |
|---|---|---|
| the core's tree nodes | a node removed or renamed, a list node's `key` changed | a new node |
| the panel and presence protocols | a message removed, a field removed or its meaning changed | a new message, a new optional field |
| the shell | a part or a field of its input removed, a place moved | a new part, a new optional field, a new icon |
| style tokens and palette | a token or colour removed | a new token or colour |
| the sign-in token | a claim removed or its meaning changed | a new claim |
| the core's public database functions and key targets | an existing signature or allowed target removed | another compatible function or target |
| formats of a plugin's files | a format gone from `reads` | a new format in `reads` |

For a plugin, review the inputs and outputs of its public actions, roles, navigation nodes and [event offers](../extensions/events/plugins.md#choose-the-recipients). A receiver may rely on the type, required fields, channel and level of an offered event.

Each version owns its tables. Changes to stored data require a migration plan for that plugin. Dependents use the gateway or declared subscriptions. Installing a dependency gives no access to its tables.

### 3.5. Installation order and cycles

**Required plugins.** The organization must already have a release in the declared range. The installer can queue a consumer while a prerequisite is disabled, but activation requires that prerequisite to be enabled. A required consumer keeps its provider from being disabled while the consumer is enabled. Omitting `optional` preserves this behavior. Format 6 also accepts `optional: false`.

**Optional plugins.** A release can declare several optional providers. Each declaration binds a passport ID to the provider's actual short name and a version range. The author can omit `source`. A supplied source is metadata only. Maxitor never fetches or enables the provider through that entry. The installer accepts either installation order.

An organization selects one release per plugin. Maxitor checks the proposed selection in both directions, including plugins already using the one being changed. An optional connection becomes available when both releases are enabled and compatible, the ID and name match and any required approval is current. A package with the same short name and a different ID cannot take its place. Replacing a release or returning to a previous one applies that release's declarations with fresh authorization.

**Cycles.** Maxitor checks all active connections, including those used only for API calls. If enabling a second plugin would close a cycle, the administrator sees the full path, such as `a → b → c → a`. The old selection stays active. Self-dependencies and duplicate declarations fail validation.

### How an optional connection appears

[Dashboard](../../packages/maxitor-plugin-dashboard/README.md) illustrates three independent decisions.

| Question | What Maxitor or the provider checks | What the member sees |
| --- | --- | --- |
| Can Dashboard run? | Its own requirements | Overview works without Notes. |
| Can it call Notes? | The direct connection within this organization and a current authorized request | An API-only connection changes no menu entries. A stopped provider permits a retry. |
| Can the member open the page for one item? | The attachment, inherited key, page role and the provider's current item authorization | One Dashboard entry under each readable Notes item. A lost parent or key hides that branch. |

The [installer](../../packages/maxitor/maxitor-core/maxitor/core/plugins/core_keys.py) rejects a foreign key to another plugin. Neither dependency type grants table access or prevents an owner from deleting an item. Neither grants journal access. See [chapter 17](tutorial/17-depending-on-another-plugin.md) for the declarations and [responsibilities](responsibilities.md#connecting-two-plugins) for the authorization checks.

## 4. Delivery

A plugin is published as a pip package (PyPI or an index of one's own) or as a ready wheel, for example attached to a release on GitHub. Inside the wheel:

```text
acme_notes/
    __init__.py
    maxitor-plugin.yaml
    app.py               # the AOA application factory
    schema.yaml          # the plugin's tables, built by the core
    foreign-keys.yaml    # optional references to published core keys
    navigation.yaml      # tree nodes and their pages
    actions/ ...
    resources/ ...
    web/                 # the frontend's sources: package.json, package-lock.json, app/ — no node_modules, no .next
acme_maxitor_notes-1.2.0.dist-info/
    entry_points.txt     # [maxitor.plugins] notes = acme_notes
```

The wheel carries the frontend's sources, never a built site: the core builds them (section 4.1), so every page on the site is drawn by one `@maxitor/panel`, the core's.

### 4.1. The core builds every frontend

The installer builds a version's frontend before it deploys the version, outside any lock, in the builder image of the running core, `maxitor-plugin-builder:<core version>`. That image is built on the host from the `maxitor` package the first time it is needed: Node 22 pinned by digest and the core's own `@maxitor/panel` and `@maxitor/tokens` under `/maxitor/lib`. The steps, the first failure ending the build:

1. the lock exists and asks for exactly what `package.json` asks for;
2. every `@maxitor/*` entry of both is pointed at the core's copy; a name the core does not carry is refused;
3. every other package of the lock is on the core's npm list (`maxitor/core/plugins/builder/npm-packages.txt`, made from the template's lock by `scripts/make_npm_list.py`) and resolved from `https://registry.npmjs.org/`; another name or host is refused by name;
4. a container fetches the packages with `npm ci --ignore-scripts`: npm downloads only the lock's checked URLs, and no code of the plugin runs;
5. a container with no network, as user 65534, runs `npm ci --offline` and `next build` with only the core's variables;
6. the standalone server becomes the image `maxitor-plugin/<schema>-frontend:<sha12>-<core version>`.

A build is recorded in `plugins.plugin_build`, one per version and core version: `building`, then `built` with its image or `failed` with the first error of the failing step — TypeScript's `app/page.tsx(12,7): error TS2322: …`, npm's `npm error …`. A version without a built build is not deployed: the install fails with `the frontend could not be built for the core <version>: <error>`, and `FrontendBuildFailedEvent` names the plugin, its version and the error.

**Upgrading the core.** `plugins.frontend_generation` keeps the core version whose builds the site serves. After an upgrade the installer builds every enabled version for the new core, one at a time, while the old builds keep serving; once every one is built, the serving version moves to the new core in one transaction (`FrontendGenerationMovedEvent`) and the runner restarts each frontend on its new image. A failed build holds the move and is tried again an hour later; a version disabled everywhere stops holding it.

**The author builds the same way.** `maxitor plugin build <path> --core <version>` runs the installer's own step in the same image and prints the image or the same first error. `--core` must be the installed `maxitor`. The template's CI builds it with the checkout's core and with the newest release of the lowest minor its `requires.maxitor` allows.

Each plugin is installed into **its own virtual environment** — `<maxitor data>/plugins/<name>/<version>/venv`. Two versions of one library in two plugins do not get in each other's way. There is one Node on the server — the one the core declared; a plugin's `requires.node` must match it.

## 5. The database

**A plugin without a database.** The passport may have no `database` section: then the plugin has neither a schema nor a role, and the installer creates none. Such a plugin keeps its state where its resources go — an outside service, the process's memory — or keeps none. The graph viewer works this way: it reads graphs from their sources and their history, not from Maxitor's database.

### 5.1. Schemas and roles

All data is in one PostgreSQL database (16 or newer). The core is in three schemas named after its domains: `platform` (accounts and their ways in), `organization` (organizations, their users and boundaries) and `plugins` (the marketplace and the plugins of each organization). Each deployed version of a plugin is in a schema of its own, `<name>_<x>_<y>_<z>` — `notes_0_3_0` beside `notes_0_4_0` — so versions live side by side and a plugin has no migrations between them. `public` stays empty and closed to everyone. No SQL names a schema: a role's `search_path` finds what it may use.

| Role | Who uses it | What it can do |
|---|---|---|
| `maxitor_core` | the core's web process and its migrations | owns `platform`, `organization` and `plugins`, writes to them; cannot create a role or a schema |
| `maxitor_installer` | the installer's process only | `CREATEROLE` and `CREATE` on the database: creates each version's user and schema, owns the version's tables, moves the rows of `plugins` through their states |
| `maxitor_plugin` | group for deployment logins | `EXECUTE` on the [core functions](#54-what-a-plugin-needs-of-the-core), including the check for the calling deployment |
| `plg_<name>_<x>_<y>_<z>` | the version's processes | `USAGE` on its schema, `SELECT, INSERT, UPDATE, DELETE` on its tables, membership of `maxitor_plugin` — nothing else: no DDL, no other schema, nothing in `public` |

A version is deployed once for all of Maxitor, in one transaction: the user (with a SCRAM verifier computed by the installer, so the plain password never reaches the database), the schema, the tables, the keys to the core, the rights. The plain password goes only into `<plugins runtime>/<schema>/plugin.env`, readable by its owner only; the version's process starts with it (bystrovmaxim/gnomon#75). The next organization on the same version builds nothing.

The core installs the database extensions (`btree_gist` for `EXCLUDE`) once; a plugin installs none.

### 5.2. A plugin declares its tables; the core builds them

A plugin carries no SQL. Its `schema.yaml` (`plugin-schema-1.schema.json`) declares tables and tables of mechanics: columns with a type from a closed list (`uuid`, `text`, `integer`, `bigint`, `numeric`, `boolean`, `date`, `timestamptz`, `jsonb`), `nullable` and a description each, the primary key, unique keys, indexes and keys inside the plugin:

```yaml
schema: 1
tables:
  item:
    description: What notes are written on, like a folder.
    columns:
      title: {type: text, nullable: false, description: The item's title, unique among the organization's items now.}
    unique:
      - [title]
  note:
    description: A note on an item.
    columns:
      item_id: {type: uuid, nullable: false, description: The item the note is about.}
      body: {type: text, nullable: false, description: The text of the note.}
    indexes:
      - [item_id]
    keys:
      - {columns: [item_id], table: item, references: [id]}   # a key inside the plugin
```

A unique key and a key inside the plugin are built with `organization_id` in front: `UNIQUE (organization_id, title)` and `FOREIGN KEY (organization_id, item_id) REFERENCES item (organization_id, id)`, so a note can point only at an item of its own organization. The key only guards: an action checks that the item exists before it writes.

The columns `id`, `organization_id`, `created_at` and `updated_at` are always added and never declared. Every table gets a primary key that begins with `organization_id` and, unless it is a table of mechanics, its `<table>_versions` with the service fields, the constraint that no two versions of a row overlap and the index of the versions in force — versioned storage holds by construction. A table's name matches `^[a-z][a-z0-9_]{0,39}$`, a column's `^[a-z][a-z0-9_]{0,47}$`; a name that does not, or a type outside the list, refuses the file before any SQL exists, and every name enters SQL only quoted as an identifier.

### 5.3. Keys to the core

A plugin **does not create** a key into the core's tables itself: it would need rights on them. The keys are declared in `foreign-keys.yaml`, and the installer creates them when it deploys the version:

```yaml
# acme_notes/foreign-keys.yaml
foreign_keys:
  - from: { table: note, columns: [organization_id, writer_id] }
    to:   { schema: core, table: user, columns: [organization_id, account_id] }
```

The file has no constraint name, no delete rule, no SQL — identifiers only, checked by a JSON schema; the source schema is always the plugin's own. A key may point at what the core offers to refer to: an organization's user (`core.user (organization_id, id)` or `(organization_id, account_id)`) and an organization (`core.organization (id)`). It is built `ON DELETE RESTRICT`, named `xfk_` and the first 16 characters of the declaration's hash. The database checks an existing key as the owner of the target table, so the version's user needs no right on it.

A key into a dependency's tables would tie one version's schema to another. The installer refuses it. To read a record from another plugin, [call its action](tutorial/17-depending-on-another-plugin.md#read-as-the-current-member).

### 5.4. What a plugin needs of the core

A plugin’s backend connects as its version’s user through its own resource. The SDK calls these `SECURITY DEFINER` functions in the organization schema. Each has a fixed `search_path`.

| Function | Answer |
|---|---|
| `change_time(organization)` | takes the organization's lock — the same every writer of the organization takes — and answers the core's change time; the plugin takes the greatest of it and one microsecond after its own last change |
| `watermark(organization)` | the organization's last change in the core's tables; the plugin takes the greatest of it and its own |
| `is_member(organization, account)` | whether the account has an active user there now |
| `member_organization(code, account)` | the organization of an address when the account is active there; NULL otherwise |
| `member_name(organization, account, at)` | the account's user's name in the organization at a moment |
| `plugin_write_selection(organization)` | the enabled installation, release, state and start of the uninterrupted enabled period for the calling deployment login in that organization |

**A transaction does not cross schemas of different owners.** An action that needs to change both the core's data and the plugin's makes two changes with two times: its own through its resource, the core's through the core's action over HTTP. A dependency's data comes the same way, through its actions. The organization's lock is still one: advisory locks are shared by every role of one database.

#### Guarding writes

Maxitor 4.28.0 and SDK 2.5.0 let a plugin reject a write that waited while its installation was removed. [Notes 0.23.0](../../packages/maxitor-plugin-template/pyproject.toml) shows the complete setup.

1. After verifying the bearer and its organization, use `InstallationAuthority.from_claims` to keep the signed `organization_id`, `installation_id`, `release` and `enabled_since` in `user.installation`. Never reconstruct them from a later lookup.
2. Expose the SDK’s `lock_write_selection` on the [storage resource](../../packages/maxitor-plugin-template/src/maxitor_notes/storage/notes_storage.py) and [wrapper](../../packages/maxitor-plugin-template/src/maxitor_notes/storage/notes_storage_wrapper.py). Include [CheckInstallationWriteAction](../../packages/maxitor-plugin-sdk/src/maxitor_plugin_sdk/check_installation_write_action.py) in every managed write transaction before the first change. It takes the organization lock and then reads the selection in a fresh statement. Missing authority or a mismatch aborts the write.
3. Cover member edits, delegated and service calls, background work, protected references and event receipts. Use the SDK’s reference admission checks. For events, run `ClaimEventAction` in the receiver’s transaction and apply the effect only when `apply` is true. Commit the receipt and effect together.
4. Test a delayed write across disable and re-enable, removal and reinstall. Verify that neither data nor receipts change under the old credential. Check that a second organization on the same release can still write.

Declare the guarantee in `pyproject.toml` once all write paths enforce it. Use the passport’s short name as the key in both groups.

```toml
[project.entry-points."maxitor.plugins"]
notes = "maxitor_notes"

[project.entry-points."maxitor.installation_writes"]
notes = "maxitor_plugin_sdk.check_installation_write_action:CheckInstallationWriteAction"
```

The installer reads the declaration from each reviewed wheel. It cannot verify the plugin’s implementation from metadata. Removal stays unavailable if any release in scope or required reference participant lacks the declaration, including an earlier release of this installation.

### 5.5. The plugin registry

The `plugins` domain tracks the marketplace, releases, dependencies, navigation and each organization’s installations. The core records changes to an installation in `organization_plugin_versions`. When the core accepts removal, it also records the exact releases and their wheel and layout digests in `plugin_removal_scopes`. The installer verifies that evidence before it deletes any data.

## 6. One site

### 6.1. Routes

The site is one origin. The core's gateway takes every request and hands it on by prefix:

| Path | Where |
|---|---|
| `/api/**` | the core's backend |
| `/p/<name>/api/<organization>/**` | a plugin's backend |
| `/p/<name>/<organization>/**` | a plugin's frontend (Next.js) — only inside the right panel |
| `/p/<name>/_next/**` | the scripts and styles of a plugin's page, for the organization of the page that asks for them (its `Referer`) |
| `/**`, including `/w/<organization>/**` | the core's frontend (Next.js): the frame and the core's pages |

The core's processes listen on `127.0.0.1`; each plugin version's backend and frontend run in Docker containers of their own, whose ports are published on `127.0.0.1` of the host only. From outside only the gateway is reachable.

**Running.** The core's process `maxitor-plugin-runner` keeps every deployed version that is enabled in at least one organization running. For each it builds the backend's image once, on `python:<x.y>-slim` with the wheel and its requirements, takes the frontend's image the installer built for the serving core version (section 4.1), and runs a container of each: as user 65534, with no capabilities, no new privileges, a read-only file system, limits of memory, CPU and processes, and a network of its own version. A container reaches the database at `MAXITOR_PLUGIN_DB_ADDRESS` and the gateway at `MAXITOR_PLUGIN_GATEWAY_URL`, as the containers see them; it gets nothing of the core's settings. A runner has a name, `MAXITOR_RUNNER_NAME` (`maxitor` by default): its containers carry the label `maxitor.plugin.runner=<name>`, and it starts, watches and removes only those, so two stands on one host never stop each other's plugins. The runner records each container's address in `plugins.plugin_process` for the gateway, starts again a container that exited after a pause that doubles up to five minutes, removes the containers of a version no organization runs, and on its own start removes every container of its name a stopped runner left.

Each plugin has its own Next.js application with its own `basePath`, its own Next.js version and its own build. The browser's address bar always holds a core address `/w/<organization>/...`; a plugin's page lives in the right panel (section 7). Today the core's frontend is built with Vite; moving it to Next.js is separate work that comes before the first plugin.

```ts
// web/next.config.ts of the plugin notes
export default {
  basePath: "/p/notes",
  output: "standalone",
};
```

### 6.2. One sign-in

1. A person signs in at the core. The core sets the session cookie `__Host-maxitor_session` — `HttpOnly`, `Secure`, `SameSite=Lax`, `Path=/`.
2. A request to `/p/notes/<organization>/**` or `/p/notes/api/<organization>/**` comes to the gateway with that cookie. The gateway checks the session and the person's membership in the organization of the address (6.5), **removes** the core's cookie from the request and adds `Authorization: Bearer <token>`.
3. The token is a JWT signed with **the core's private key** (Ed25519, `EdDSA`) and lives 60 seconds:

```json
{
  "iss": "maxitor",
  "aud": "io.github.acme.notes",
  "sub": "user:7f3c…",
  "sid": "…",
  "org": "acme",
  "organization_id": "72f6e1d3-83ae-4770-a1b7-374c66addbfd",
  "installation_id": "60aee756-8136-4638-8278-756c6e4a95ed",
  "release": "bad1b813-248a-4617-99ad-660965278b23",
  "enabled_since": "2026-10-01T10:00:00Z",
  "roles": ["member"],
  "iat": 1794211200,
  "exp": 1794211260
}
```

4. The plugin's backend checks the token with the standard `JwtAuthCoordinator` by the core's JWKS (`MAXITOR_CORE_JWKS_URL`, `/api/v1/jwks` through the gateway), with `EdDSA` as the algorithm and its own `id` in `aud`. It does not go to the database for the session. The core's own session token stays `HS256`: only the core checks it (constitution 1.7.0, rule 56).

The decision is the core's action `PassRequestAction` (`POST /api/v1/gateway/pass`); the gateway — the core's Next.js application, `proxy.ts` — asks it at the backend's inner address and refuses that address from outside the site.

What this gives:

- **a plugin cannot forge a token** — it has only the public key; that is why the signature is asymmetric and not a shared `HS256` secret;
- **a plugin cannot use someone else's token** — a token for `notes` does not pass `aud` in `tags`;
- **a plugin does not see the session** — the cookie never reaches it, and a person's sign-in cannot be stolen from a request;
- **the organization is the address's, checked** — `org` is the organization of the address the gateway has checked membership in;
- **the roles are the core's** — a plugin has no roles of its own: the token carries the person's role in the core in that organization, read from the core's tables when it is issued — `member` for every active user, `administrator` added for its administrators, `service` for a plugin's own call with no person. An administrator is appointed and dismissed in the core's Settings → Users, and the token issued next carries the mark as it is then. A plugin guards its actions with `MemberRole`, `AdministratorRole` and `ServiceRole` of `maxitor-plugin-sdk`; its passport declares no roles;
- **sign-out** — the core deletes the session; issued tokens expire within a minute.

The gateway lets changing requests through only with its own site's `Origin` header — protection against request forgery together with `SameSite=Lax`.

### 6.3. A plugin's frontend and its backend

- A Next.js **server component** takes the `authorization` header of the incoming request and goes with it to its own backend at the inner address from the environment (`MAXITOR_PLUGIN_API`), under the same route prefix as the gateway's: `${MAXITOR_PLUGIN_API}/p/<name>/api/<organization>/...`. The token is issued for this plugin; the backend accepts it.
- A **client component** calls `/p/notes/api/<organization>/...` by a relative path: the page in the panel is opened from the same origin, the browser sends the cookie, and the gateway replaces it with a token.

A plugin's frontend keeps and receives no secrets.

### 6.4. A plugin calls another plugin or the core

For each backend request, use the verified organization and original bearer with `GatewayClient`. Its [availability check](core-api.md#discover-a-connection) accepts one declared ID. It returns a connection flag and one flag per local attachment, without the administrator's diagnostics. Check the flag relevant to the feature. A missing attachment can leave the API available.

Send the original bearer to `MAXITOR_GATEWAY_URL/p/<name>/api/<organization>/...`. The proxy exchanges it for one direct request. The runner checks the selected releases, current actor and exact operation before dispatch. The provider checks the object and action. User writes also require a current writable tab. Use a service identity only for an explicitly supported background operation. Never use it to repeat a refused member request.

A definitive refusal clears protected content. On a temporary failure retry the same source with fresh authorization. Keep unrelated pages usable.

### 6.5. The organization in the address

A person may belong to several organizations, and a link to a colleague must open the same organization. So the organization is not a setting of the session but **the first segment of every address**: the panel's (`/w/acme/notes/items/4f1c`), a plugin's page in the panel (`/p/notes/acme/items/4f1c`) and a plugin's backend (`/p/notes/api/acme/items/4f1c/notes`). Its value is the organization's `code` — a short ASCII name, as rule 61 of the constitution requires of identifiers in addresses.

An address comes from the client, so it is checked, never trusted:

1. **The gateway checks membership.** The session gives the person's `id`; the core's membership table says which organizations that person belongs to — the organizations they registered or were invited into and accepted, where their user is active now. A request whose organization the person does not belong to is refused with `404` by the gateway and reaches neither the core's actions nor a plugin — it does not even reveal whether the organization exists. The state is read on every request: a user blocked by an administrator is a stranger from their next request on, with no session to revoke.
2. **The token names it.** The token the gateway issues for the plugin carries `org` — the organization it has checked — and the person's roles in that organization only.
3. **The plugin checks again.** The action takes the organization from the request path and verifies the account in the token. A database plugin can use `member_organization` or `is_member` through the [SDK](core-api.md#organization-and-time). The plugin checks access to the specific record before returning it.
4. **Every query is bound to it.** `organization_id` stands in every condition of every query, as versioned storage requires; its value is the checked organization, never a field of the request body.

The core's row has an organization switch: it goes to the same page of another organization, or to its root when that page does not exist there. The presence roster uses the organization and panel path. Each independent tab chooses its own moment.

### 6.6. Who may call an action

An action of a plugin answers three questions in three places, in this order:

| Question | Where | What it answers with |
|---|---|---|
| Does the person hold a role that may do this? | `@check_roles` on the class | a refusal naming `check_roles` |
| May the person touch this organization and this object? | one `@access_decide` method | `Allowed()`, `Refused("REASON")` or `FORBIDDEN_OBJECT` |
| What does the action do? | aspects | the result |

`@access_decide` is AOA's step for the object a call is about. An action has at most one, it is never inherited, and the graph shows it beside the role check. It runs after `@check_roles` and before every aspect, so no aspect runs for a person who may not touch the object.

The step checks the organization first: the organization of the address must be one the person of the token belongs to. Then it checks the object's own rule, where there is one — "only the writer may edit the note", "a closed note is not changed". A stranger to the organization and a stranger to the object get `FORBIDDEN_OBJECT`: one answer for "there is no such thing" and "it is not yours", so the refusal does not tell whether someone else's organization or object exists. `Refused("REASON")` is for a rule whose reason the person may know, such as `NOTE_CLOSED`.

AOA turns a refusal into `AccessDenied`, which carries the verdict: the step that refused and the reason, when there is one. HTTP answers it with `403`. The same decision answers a question without a call: `check_access_decide` tells the page whether to show a button, and runs no aspect.

The step gets no state of the action, so an aspect that needs the organization's `id` looks it up again — one light query. If the membership ended between the decision and the aspect, the aspect refuses with the same `FORBIDDEN_OBJECT` and touches nothing.

### 6.7. What an action writes to the log

Every domain of Maxitor — the core's and every plugin's — lists the events its actions may write: `events = (...)` on its `BaseDomain`. That makes the domain a typed zone of AOA. A method that writes declares its events with `@emits(...)`, and writes only those, each as an instance of a `BaseEvent` subclass whose typed fields are the line's variables:

```python
class NoteAddedEvent(BaseEvent):
    note_id: str = Field(description="The note added")

@summary_aspect("Add the note")
@emits(NoteAddedEvent)
async def add_summary(self, params, state, box, connections):
    ...
    await box.info(Channel.business, "Note {%var.note_id} added", NoteAddedEvent(note_id=note_id))
```

A line with no event, with loose variables, or with an event the method does not declare is refused when it is written; an `@emits` outside the domain's list fails the build. A domain that writes nothing declares `events = ()`. `maxitor plugin check` refuses a plugin whose domain lists no events. No event carries a password, a code, a token or a secret, and an email only masked.

## 7. The frame: the tree and the right panel

The Maxitor screen is always one: on the left the navigation tree, at the top the core's row (organization, moment, the path to the open node, people on this page, user), on the right the right panel, a grey field with dots. The frame belongs wholly to the core. A plugin is given one thing — the content of the right panel while its node is open. A plugin does not draw and cannot change the tree, the row or the panel's look. Into the tree it only **adds its nodes** by a YAML declaration, and the core builds the tree.

```text
┌────────────────┬──────────────────────────────────────────────┐
│ tree           │ core row: organization · moment · path · …   │
│  Notes         ├──────────────────────────────────────────────┤
│   ▾ Payments   │ ·  ·  ·  ·  ·  ·  ·  ·  ·  ·  ·  ·  ·  ·  ·  │
│      Notes   ◀ │ ·  ·   a plugin's page in the right panel ·  │
│      Draft     │ ·  ·  ·  ·  ·  ·  ·  ·  ·  ·  ·  ·  ·  ·  ·  │
│  Settings      │ ·  ·  ·  ·  ·  ·  ·  ·  ·  ·  ·  ·  ·  ·  ·  │
└────────────────┴──────────────────────────────────────────────┘
```

A node opens in one of two ways, and its author picks which in `navigation.yaml`. It either **expands** — its children appear under it in the same tree, as they always have — or it is **entered**, as one enters a folder: the left panel then holds only the children of that node, and the node itself stands at the top of the panel, across its whole width. An entered node carries "›" instead of the arrow and reads nothing of its children before the click.

The panel therefore shows one **level** at a time. The head of the tree has two buttons, collapse and the arrow; the arrow is **Back** — it returns the panel to the level it showed before the last entering, with what was expanded there still expanded, opens no page, and is off at the root. The row's **crumbs** are built from the entered levels and the open page only: the organization, each entered node down to the head of the panel, then the page — never a node that was merely passed by expanding. A click on a crumb steps the panel out to its level. An address names the page alone, so a reload or a shared link enters every entered node above it and lands where the person was; what was expanded in those levels lives in the page's memory and does not come back with the address.

### 7.1. The core's tree

The core's file `navigation.yaml` describes the structure of the core's tree. Every node with an `id` is an attachment node: plugins' nodes may stand under it. The core keeps no data of its own beyond organizations, people and plugins, so its tree is short: the organization's settings at the foot of the tree. Everything else in the tree comes from plugins, each in a section of its own or under a node of a plugin it depends on.

```yaml
navigation: 4
nodes:
  - id: settings
    title: Settings
    icon: settings
    order: 10000                       # at the foot of the tree
    roles: [administrator]
    opens: enter                       # entered: the panel holds Plugins only, Settings at its head
    children:
      - id: settings.plugins
        title: Plugins
        order: 100
        page: /settings/plugins
```

| Field | Rule |
|---|---|
| `id` | `^[a-z][a-z0-9_.-]{0,62}$`, unique within its owner at any depth; a node's full name is `<owner>:<id>`: `core:settings`, `notes:item` |
| `title` | text for an ordinary node; a list node's instances get their titles from `source` |
| `icon` | a name from the core's icon set; there are no pictures of one's own in the tree — the tree looks the same everywhere |
| `order` | the order among the children of one parent; the core steps by 100 so plugins have room to stand |
| `page` | the template of the page's path inside the owner; `{name}` is a parameter of the scope; a node without `page` only groups |
| `each` | makes the node a list: `source` is a reading action of the owner, `key` the name of the instance's parameter |
| `roles` | the owner's roles needed to see the node |
| `opens` | `expand` or `enter`, required on every node with children and refused on a node without: it says how the node opens (7) |
| `children` | children |

**The scope of parameters.** Each instance of a list node adds its key to the scope (`item_id`). Every descendant sees the parameters of all list nodes above it and puts them into `page` and into the parameters of its own lists. That is how contextual items come about: "Draft" under every item of the template knows its `item_id`.

The full names of the core's nodes are its contract with plugins: renaming or removing a node is a change of the core's major version, and the plugins' `requires.maxitor` catches it.

### 7.2. A plugin's nodes

A plugin describes its nodes in its own `navigation.yaml` and attaches each of its top nodes: to a node of the core, to a node of a direct dependency, or to the root of the tree.

```yaml
# acme_notes/navigation.yaml
navigation: 4
nodes:
  - id: notes
    attach: root                       # a section of its own in the root of the tree
    title: Notes
    icon: note
    order: 500
    page: /
    roles: [member]
    opens: enter                       # entered: the panel holds the items only, Notes at its head
    children:
      - id: item                       # a list node: one instance per item of the organization
        each:
          source: list_items           # a reading action of the node's owner
          key: item_id                 # the parameter each instance adds to the scope
        roles: [member]
        opens: expand                  # expands where it stands, inside the level of Notes
        children:
          - id: item-draft                 # the person's own changes over the published notes
            title: Draft
            icon: note
            order: 100
            page: /items/{item_id}
            roles: [member]
          - id: item-published             # everyone's notes of the revision in force, read only
            title: Published
            icon: note
            order: 110
            page: /items/{item_id}/published
            roles: [member]
```

A plugin may have several top nodes, each attached on its own: a section in the root, a page under the core's settings, pages under a dependency's nodes. A plugin `reviews` that depends on `notes` puts a page under every item of it: `attach: notes:item`, `page: /items/{item_id}/reviews`, and gets `item_id` from the list node it stands under. It may attach to any node of `notes` that has an `id`, at any depth — it knows them from its dependency's package — and those full names are part of `notes`' contract (section 3).

The rules of attachment:

- `attach` is `root` or a full node name `core:<id>` or `<name of a direct dependency>:<id>`. Attaching to a node of a plugin that is not a dependency is impossible: it may not be there.
- **A plugin only adds.** Hiding, renaming, moving or removing someone else's node, or putting anything into the core's row, is impossible — the file has no such fields.
- `order` works among the children of one parent; on a tie the core comes first, then plugins in dependency order, then by `id`.
- A plugin node's `page` is a path inside the plugin itself; the core builds the address (7.5).
- A list's `source` is a reading action of **the node's owner**: a plugin lists records only with its own actions.

### 7.3. The tree builder

The tree is built neither in the browser nor from YAML on every request. Every node of a version's `navigation.yaml` is read once, when the version is checked for the marketplace, into the table `plugins.plugin_node`: its full name, the node it stands under, its order, title, icon, page template, list source and key, and roles. An organization's tree is the core's nodes and the nodes of the versions enabled in it, joined in dependency order; each node gets the scope of parameters the list nodes above it define. At run time nobody reads YAML.

The builder runs three times, and a refusal cancels the operation that asked for it:

- **when a version is checked**, on its file alone: the rules one file shows (1–4, 6–9 below) and an attachment to the core;
- **when a plugin is installed or enabled** in an organization, on the organization's enabled plugins with it added: the attachments to a dependency (2) and the parameters an attachment gives (4); the refusal is `navigation` with the reason in words;
- **when the core starts**, on the core's own file: a core whose tree does not hold does not start.

A missing optional provider, target or inherited key hides the affected branch, including separately declared descendants. The core retains the declaration and restores the branch once when it becomes usable. Required parents remain strict. An API-only connection has no effect on root order.

The builder refuses when:

1. a file is navigation format 1 or 2 ("navigation format 2 is not read; write format 4 with tree nodes only"), a node with children says no `opens` or a node without children says it (named: "'item' has children and no opens; write opens: expand or enter"), a node declares `history`, `room` or `controls` (named: "'item-draft' declares history; …"), or the file fails the JSON schema (`navigation-4.schema.json`): an unknown field, a wrong `id`, an unknown icon, an `opens` that is neither `expand` nor `enter`;
2. `attach` points at a missing required node or at a plugin outside the owner's direct dependencies,
3. an `id` repeats within one owner;
4. a local parameter is undefined or a required parent fails to supply an inherited parameter,
5. two list nodes with the same `key` stand one under the other;
6. two nodes of one owner have the same `page` template — an address must point at one node;
7. a list's `source` names no action of the owner: no file `actions/<name>_action.py` or `history/<name>_action.py` in its package; this is checked from the wheel, before any organization can install it.

### 7.4. List nodes at run time

Ordinary nodes come to the browser from the built tree, filtered by roles, in one action of the core. A list node's instances load when its parent opens: the core calls the owner's `source` through the gateway with the person's token, the organization, the scope's parameters and the moment.

```json
// the input of a list action: the list node `item` of the template stands under its root, so its scope is empty
{ "organization": "acme", "params": {}, "at": "2026-11-08T10:15:00.123456Z", "limit": 50, "after": null }
// the output
{ "entries": [ { "key": "4f1c…", "title": "Payments", "icon": "folder" } ], "next": "4f1c…" }
```

- The core calls a list at `GET /p/<name>/api/<organization>/lists/<source>?<scope parameters>&at=…&limit=…&after=…`; a page may read the same actions for the options of its own controls.
- Titles are plain text; the tree has no markup.
- A list is read **at the panel's moment**: at a past moment the tree holds the records that existed then.
- A long list comes in parts of 50; its last row is "More…", which reads the next part with `after`.
- A parent with no visible children and no `page` is hidden.
- If a plugin's list does not answer, only its branch shows the error; the rest of the tree works.

### 7.5. The panel address

Every page in the right panel has one address in the browser's address bar:

```text
/w/<organization>/<owner>/<page path>?<page parameters>&at=<moment>

/w/acme/core/items/4f1c/overview
/w/acme/notes/items/4f1c?author=me&view=table&at=2026-11-08T10:15:00.123456Z
/w/acme/containers/products/42/containers?state=running&view=grid
```

- **The organization** comes first; a plugin's `page` templates never mention it — the core puts it in front of every path (6.5).
- **The path** is `page` with the scope's parameters put in; each value is encoded as a path segment.
- **Page parameters** are filters, the view mode, sorting, the open record, the tab. The rule: **if a person opening the address again must see the same thing, it is in the address.** Outside the address there is only the fleeting: hover, scrolling, an open drop-down, unsaved input.
- **Reserved** are `at` (the moment) and every name starting with `_`; the rest belong to the page.
- No `at` means "now": the page reads at the watermark and rereads itself when it moves ([versioned-storage, section 4](versioned-storage.md)). The moment's string is opaque and never passes through `Date`.
- From the address the core finds the node by matching the templates backwards, opens the path to it in the tree, highlights it and loads the titles of the instances on the way.
- The address is **the only source of the panel's state**: a reload, a link to a colleague, Back and Forward give exactly what was there.
- The core's own pages live under the owner `core`: Settings → Plugins is `/w/<organization>/core/settings/plugins`.

**History entries.** A discrete change is a new entry (`push`): the mode changed, a filter was applied, a record opened, a tab chosen. A continuous one replaces the entry as it goes (`replace`) and adds one new entry at the end: typing a search, zooming, dragging.

### 7.6. How a plugin gets the panel

The core draws the grey field with dots and lays a transparent `iframe` over it with the address `/p/<name>/<organization>/<path>?<parameters>&at=…`. The plugin's page draws only its content on the field — with the components of `@maxitor/panel`, so that cards, tables and toolbars look as everywhere else in Maxitor. `@maxitor/panel` makes the document's background transparent; a plugin sets no background of its own.

Why an `iframe`, and not shared components in one application, nor separate sites with a header of their own:

- the frame does not depend on a plugin's code: the styles and scripts of a plugin's page do not reach the tree and the row by layout (this is not a security boundary, see section 9);
- a plugin stays a full Next.js application with its own version and build;
- moving between nodes of different plugins does not reload the frame: the tree keeps its open nodes, its scroll and the tab’s presence connection.

The core and the plugin's page exchange `postMessage` messages. Each side accepts a message only if `event.origin` is its own origin and `event.source` the expected window; a message of an unknown shape is dropped.

| Message | Direction | Meaning |
|---|---|---|
| `panel.ready {build, shell, shellVersion}` | plugin → core | the page is ready; `build` is the plugin's version, `shell` whether it renders the shell of `@maxitor/panel`, and its version |
| `panel.history {history}` | plugin → core | how the page answers the time scale (7.9), when it opens and whenever it gives a new one; the core keeps the last |
| `panel.hidden {anchors}` | plugin → core | what the page holds but its filters leave out now |
| `panel.navigate {path, query, mode}` | plugin → core | a person changed the page's state; `mode` is `push` or `replace` |
| `panel.title {text}` | plugin → core | the page's title for the path in the core's row and the browser tab |
| `panel.open {owner, path, query}` | plugin → core | go to a page of the core or of a direct dependency |
| `panel.keys {key}` | plugin → core | Shift and an arrow pressed in the page: the core steps the moment (← →) or a comparison's changes (↑ ↓) |
| `panel.pointer {chain}` | plugin → core | the anchors under the pointer, the deepest first, or none; at most once a frame |
| `panel.choose {chain}` | plugin → core | an element chosen: a click, a selection, a step |
| `panel.shown {chain, anchor, held, hidden, brought}` | plugin → core | what the page did with `panel.mark` or `panel.bring`: the anchor it showed, whether it was the deepest, whether its filters hide it, whether it moved the camera |
| `panel.counts {added, removed, changed}` | plugin → core | what a comparison counts, for the pill |
| `panel.now {}` | plugin → core | back to now, one moment: after the page's own writing in the past, a rollback |
| `panel.location {path, query, at, against, side, milestone}` | core → plugin | the address or the page's context changed not by this page's action: Back, a tree node of the same plugin, a change of moment or of mode, following a person (section 8) |
| `panel.watermark {at}` | core → plugin | the watermark moved; a page without `at` rereads its data |
| `panel.mark {chain}` | core → plugin | light the deepest anchor of the chain the page holds, if it is in view; none clears |
| `panel.bring {chain}` | core → plugin | bring the deepest anchor the page holds into view, keeping the zoom, and light it |
| `panel.step {delta}` | core → plugin | Shift + ↑ ↓ pressed in the core's frame: step the comparison's changes |

**"Now" moves for a plugin's changes too.** Every change a plugin writes takes its time from the core's `change_time(organization)`, which keeps that time in the core's table `organization_clock` within the same transaction; `watermark(organization)` reads it beside the core's own tables. The frame asks for the watermark every 2 seconds while a page without `at` is open and sends `panel.watermark` when it moved, so a note a colleague wrote reaches the page once it is committed.

Rules:

- **Inside the `iframe` a plugin creates no history entries.** The router of `@maxitor/panel` (`usePanelRouter`) changes the `iframe`'s address only by replacing, and the core creates the history entry in the window's address. Otherwise each action would give two entries, and Back would have to be pressed twice.
- **A page does not answer `panel.location` with `panel.navigate`.** It rebuilds its view from the new address silently; `panel.navigate` is sent only on a person's action.
- A tree node of the same plugin — `panel.location` without a reload; a node of another owner — a new `iframe` address.
- A page builds its view **from its address only**: on the server from `searchParams`, after `panel.location` from the new address.
- `/p/<name>/<organization>/...` opened outside the panel (the gateway sees `Sec-Fetch-Dest: document`) is redirected to `/w/<organization>/<name>/...`. Responses of `/p/**` carry `Content-Security-Policy: frame-ancestors 'self'`.
- A page that has not said `panel.ready` within 15 seconds is shown as not answering, with Try again; the tree and the top row keep working.
- `panel.open` checks the actual source, tab, view, direct relationship and authorized destination. Opening a saved link checks the member and destination independently.
- `panel.pageUnavailable` reports a definitive loss of the item at the current path and scope. The host rechecks access before showing **No such page**.
- The core draws its own pages in the panel itself, without an `iframe`, by the same rules of the address.

```tsx
"use client";
import { usePanelRouter, usePanelQuery } from "@maxitor/panel";

export function NoteRow({ note }) {
  const router = usePanelRouter();
  const { open } = usePanelQuery();
  // one history entry per opened note; the core changes the window's address
  return <li aria-selected={open === note.id} onClick={() => router.push({ query: { open: note.id } })}>{note.body}</li>;
}
```

### 7.7. The canvas

A plugin has no canvas of its own. There is one canvas for all of Maxitor — the component `<MaxitorCanvas>` of `@maxitor/panel`, released by the core. Its first user is the graph viewer: the ERD, the map, the events explorer and the lifecycle, which today each draw their own field, move onto it when they become a plugin. So all plugins behave alike not by agreement but because it is one piece of code.

The core's canvas gives everything that belongs to the canvas itself:

- **moving and zooming** — dragging, the wheel, pinching, keys, zoom limits, inertia; a plugin writes no gestures of its own and cannot change them;
- **fit** and the zoom, which stands first in the shell's bottom bar (7.8); the keys `+` and `-` zoom, `0` fits, the arrows move; the zoom stays between 10% and 400%;
- **the field of dots**, standing still as the ERD's while the picture moves over it;
- **the camera**: converting screen coordinates into canvas coordinates and back;
- the leader’s camera and the private group’s pointers on readable records (section 8).

A plugin puts only its **content** into the canvas, in canvas coordinates — nodes, lines, labels — and may ask the canvas to show a place:

```tsx
<MaxitorCanvas bounds={scene.bounds}>
  {scene.nodes.map((node) => <ServiceNode key={node.id} node={node} />)}
</MaxitorCanvas>

const canvas = useCanvas();
canvas.fit(scene.boundsOf(selected));   // show the selection; the gestures stay shared
```

The viewport — position and zoom — **is not written into the address**: everyone has their own screen. An attached follower sees the same scene point at the top-left corner and the same absolute zoom. A narrower window crops the right edge. The layer tabs keep their distance from the same records in either window.

**The way out.** A plugin with its own rendering engine (WebGL, its own graph library) draws inside `<MaxitorCanvas engine={adapter}>`: the adapter gets the camera from the canvas and draws by it. The gestures, the field, zoom controls and camera reporting come from the canvas.

Lists, cards and forms also use `MaxitorCanvas`, including core administration. A page may supply `initialCamera={{x, y, zoom: 1}}` to start at readable 100% without automatic refitting when data changes. Explicit user zoom and Fit remain available. Editing forms use the shared `Dialog` portal outside the transformed scene.

### 7.8. Controls: the shell of every page

Every page of every plugin shows its controls in the same places and with the same look, and every page sets its own. What a page offers depends on its data — a drawing of events has three layers with counts read from its graph and a filter section only in a comparison — so no file written beforehand describes it. **The page gives, the shell draws.** `PanelPage` of `@maxitor/panel` is the root of every page; the page gives it data when it opens, and it draws each part in its place and writes each value into the address. The core draws nothing over the panel, and `navigation.yaml` says nothing of controls.

| Part | Place | What the page gives | What the shell decides |
|---|---|---|---|
| filters | top left | sections of three kinds — a choice of values (a colour disk of the palette, a label, absent from the data), a text, a range of numbers or dates — and which choices paint | 148 px, an accordion with one section open; a long choice's search and "N more"; the paint switch when two sections paint; one button and a sheet from below on a phone |
| layer pills | fixed top centre, outside the canvas | options with optional icons and counts; optional `param` and accessible `label` | one chosen; `layer` unless `param` names a page choice such as `tab`; icon-bearing choices compact on phones, text-only choices keep their labels |
| bottom bar | bottom left | sections after the zoom, each behind a hairline: a choice of one, buttons, a switch; each item an icon of the shell's set | zoom out, the percentage, zoom in and fit first on a canvas; sections that do not fit fold into "⋯" on a phone |
| page actions | top right, bottom right on a phone | buttons such as "New note" | shown only now: in the past and in a comparison everything is read only |
| change stepper | the page actions' place | nothing: the time scale puts it there in a comparison (7.9) | the actions and the stepper never stand together |

```tsx
<PanelPage
  title="Containers"
  layers={{ default: "services", options: [
    { value: "services", label: "Services", icon: "domain", count: counts.services },
    { value: "jobs", label: "Jobs", icon: "action", count: counts.jobs },
  ] }}
  filters={[{ title: "State", param: "state", rows: [
    { key: "running", label: "Running", colour: "green" },
    { key: "stopped", label: "Stopped", colour: "grey" },
  ] }]}
  bar={[{ kind: "choice", param: "view", default: "graph", options: [
    { value: "graph", title: "Graph", icon: "cards" },
    { value: "table", title: "Table", icon: "table" },
  ] }]}
>
  <MaxitorCanvas bounds={scene.bounds}>{nodes}</MaxitorCanvas>
</PanelPage>
```

The rules of controls:

- **Each control is an address parameter.** The layer is `?layer=jobs`, a choice `?view=table`, a filter `?state=running` (the options switched on are listed; no parameter — everything is on), the paint switch `?paint=<section>`. The default is not written. So Back, a link and following work for controls by themselves (7.5, section 8).
- **What a server page gives is data.** Filters, layers and choices are plain values the shell turns into writes of the address; only a button, a switch and an action carry a function, and come from a client component.
- **A value that is gone gives way.** A layer or a choice the page no longer offers falls back to its default, written once in place, so Back does not return to it.
- **The core's names are the core's.** `at`, `mode`, `from` and every `_…` are written by the core; a page carries them as the address holds them and may not change them. The panel router refuses such a write — an error in development and in tests, a line in the console in production — and the core refuses it too, and a parameter named like one of the node's path parameters.
- **Colours come from the palette** (`colour: green`), icons from the shell's set: a plugin's buttons look like every other plugin's.
- **The content field is the plugin's.** Every page keeps its canvas content clear of the shell controls. Inside it a plugin lays out what it likes.

**Three kinds of filter.** A section is a choice of values, a text or a range, and that is all; a filter that is on or off is a choice of one value.

| Kind | What the page gives | How it shows | Address |
|---|---|---|---|
| choice | `{title, param, rows, paints?, search?}`, rows in the order of how many records each holds | a colour disk — a person's disk with initials — and a label per row, no counts; more than eight rows: a search at the top, the first eight and "N more" | the rows switched on, absent when all are: `?status=active,trial` |
| text | `{kind: "text", title, param, placeholder}` | a row with a magnifier and a field, in the page's words ("Account or email") | what is typed: `?q=anna` |
| range | `{kind: "range", title, param, unit, min?, max?, presets?}` | two rows, From and To; a number typed in the row; a date chosen in the date range picker, the date first and how a moving bound is set under it | the bounds as written, either side open: `?balance=100..250`, `?created=now-90d..now` |

A range of dates is named by its column ("Created"), never "Time", and never takes the time scale's look. A bound that moves with today — `now`, `now-90d`, `now/M`, `now-1y/y` — is counted from the real today whatever moment the page is read at. The page filters its own data by its address; it tells the core what its filters hide with `usePanelHidden(anchors)` (`panel.hidden`), so a pointer at a hidden row shows as hidden. Moving the paint switch repaints the content and opens the section it paints by.

**The date pickers.** `openDateRangePicker({anchor, unit, min, max, value, presets})` answers `{from, to}` as the address writes them, or `null` when closed without a choice; `openDatePicker` with the same arguments answers one date. Both follow Apple's layout in Maxitor's colours and sizes: the core's ready stretches (today, the last 7, 30 and 90 days, this month, quarter and year, last year) with the page's own under a hairline, fields that take typing (`5 Mar 2026`, `2026-03-05`, `today`, `30 days ago`, `30d`) with an arrow that makes a date move with today or fixes it, two months (one for a date and on a phone) with wheels behind a month's title, and the foot with the choice in words. Nothing changes before Apply; Cancel, Escape and a press outside leave everything as it was. On a phone both are sheets from below with the ready stretches as chips.

**A list lies whole on the canvas.** `DataTable` is a card at its full length in canvas units, moved and zoomed by the camera like everything else: no scroll of its own, no pages. Only the rows inside the view are drawn, and the canvas knows every row's place by its anchor (`useCanvas().locate`). Its head — the list's name, how many rows pass of how many, the column names — sticks to the top of the view while the rows go up under it. A column has a title and a kind of cell: text, mono, number, date, person, status. Several lists, a scheme and a picture lie on one canvas, each list with its own head.

**The shell's boundary.** `maxitor-plugin-check` refuses a frontend whose page does not render `<PanelPage>`, which places an element `fixed`, or which raises a layer to the shell's (`--mx-layer-shell`, 30) or above, naming the file and the line; positioning, another component kit and the plugin's own colours inside the content field pass. `panel.ready` carries `shell` and the shell's version; a page without the shell opens under a red strip "This page has no Maxitor frame" on the local stand and in development, and is written to the console elsewhere.

**Styles come from one place.** The package `@maxitor/tokens` holds colours, the palette (`grey`, `blue`, `green`, `amber`, `red`, `violet`, `teal`, `pink`), radii, shadows, blur, type sizes and spacing as CSS custom properties `--mx-*`; the core's frame and the shell and components of `@maxitor/panel`, with which a plugin draws its controls and its content (cards, tables, nodes on the canvas), draw with them. The core's check `check-tokens.mjs` holds the frame and `@maxitor/panel` to them.

### 7.9. History: what a page gives the time scale

Every page reads any past moment: that is versioned storage, and needs no declaration. The core has one time control for every page — the pill on the right of the top row and the card hanging from it with the time scale — and draws the history of the open page from what the plugin gives. **The page sets the scale up, in its code**, through `PanelPage`: when it opens and whenever it gives a new one. Nothing of a page's history is declared in `navigation.yaml`; the passport says which comparisons the plugin's pages may draw.

```yaml
# maxitor-plugin.yaml
history:
  compare: [diff, side_by_side]     # the comparisons the pages can draw; none: one moment only
```

```tsx
<PanelPage
  title="Published"
  history={{
    read: "list_published_notes",    // the page's reading action: over a stretch it gives the page's own bars
    milestones: "list_note_history", // the milestones in a stretch
    card: "note_milestone_card",     // one milestone's card
    kinds: {                         // the page's vocabulary of points, in the legend's order
      published: { tone: "purple", look: "filled", lead: "solid", term: "Published", def: "The notes as they were published…" },
      rollback: { tone: "red", look: "filled", lead: "solid", term: "Rolled back", def: "A publication that brought back…" },
    },
    // small: "…" promises small points, flag: "…" flags; compare: [...] narrows the passport's list, never widens it.
    actions: [{ on: "milestone", kinds: ["published", "rollback"], title: "Roll back to {ref}", action: "rollback_publication", ask: true }],
  }}
>
```

A page that gives no history is offered one moment only, with no bars and no milestones. The core checks every name against the version's actions — `actions/` and `history/` alike — and its passport's comparisons, and every kind against its own words: a tone of its palette (`neutral`, `purple`, `blue`, `green`, `amber`, `red`), a look (`filled`, `hollow`, `dashed`), a lead (`solid`, `dashed`), at most 12 kinds. What does not hold is refused by name — an error in development, a line in the console elsewhere — and the rest kept.

- **Bars** count the page's changes in each stretch — added green, changed amber, removed red — and get finer as one zooms in, from a week to a second. A page that names no `bars` of its own gets them from its reading action run over the stretch: the same query and filters with the SDK's stretch condition, grouped by `maxitor_plugin_sdk.history.bars_of`. So the bars count exactly what the page shows.
- **Milestones** are the events that matter on their own — a pull request, a release, a publication —, each a point where it happened, of one of the page's `kinds`. A milestone may be `small` only when the page promised `small`, and carry a `flag` only when it promised `flag`; the core drops and names one that breaks a promise. A milestone that is no state at any moment — an open pull request — gives `opens`, a page path choosing it opens without changing the moment.
- **A card** is the plugin's list of blocks — `line` (a badge, a reference, how long ago), `title`, `text`, `fields`, `person`, `chips`, `warn` —, drawn by the core from data alone; no control of the plugin runs in the core's frame. The `comment` of the milestone in force stands under the scale.
- **The legend** behind the card's "i" is built from the same setup: the page's kinds with their words, Bars only with bars, Size, Flag and Three points only with what the page promised, the core's marks and keys always.
- **An action on a milestone** stands in the page's corner exactly when the moment is that milestone and never in a comparison; the page carries it out — the template's Roll back publishes a past revision again as a new one.
- **Where the core asks.** `GET /p/<plugin>/api/<organization>/history/<action>` through the gateway, with the open node's path parameters, the page's own address parameters, the stretch and the bar's width — never what is on the screen —, so an answer below the watermark never changes and is kept.

**Comparing.** The card's switch offers what the page offers: **One**, **Diff**, **Side by side**. A comparison adds `mode` and `from` to the address beside `at`; like `at` they are the core's, and a page may not write them. The core lays out the panels and gives each page its **context** with `panel.location` — One: `at`; Diff: `at` is B and `against` is A; Side by side: panel A `at` A, `against` B, `side` `a`, panel B the other way round —, and `milestone`, the id of the milestone `at` stands on exactly. A page reads it with `useMoment()` and draws one canvas from it, never knowing how many panels there are. It marks each element with `data-change` and `@maxitor/panel` gives it the graph's ERD look: the change's colour, a soft halo under it, and everything unchanged faded while the changes paint — drawn whole again under the pointer or when the other panel lights it. `ChangeStepper`, `DiffCard`, `StatusIcon` and `VersionsBetween` of `@maxitor/panel` step through the changes and show each one, the card standing beside its element; `useCounts` sends the pill its counts.

**Anchors.** In Side by side, Track follows one element through both panels: the canvas reports the chain of `data-room-anchor` values under the pointer, the core lights the deepest one the other panel holds, brings a chosen one into its view, and writes the note when it cannot — "Not in A", "`email` is not in A · showing Account", "Hidden by the filters", "Brought to the centre".

The shapes are `maxitor-plugin-sdk`'s `history-2.schema.json` and `PageHistory` of `@maxitor/panel`; [the history of a page](history.md) is their reference, and [compatibility](compatibility.md) says which version of the core brings each part.

## 8. Presence and following

### 8.1. Starting from the header

A signed-in tab opens one connection to `/api/v1/organizations/{code}/presence`. The header shows each person once, on the page of their most recently active tab in this organization. The people appear to the left of the time scale and profile. Your own circle appears while someone follows you. When a colleague starts following you, their name appears in a notice. It stays in that tab until you dismiss it. Selecting a circle opens that person’s card. **Follow** creates a private group or connects the follower to an existing group. The overflow button opens the roster.

For example, Anna follows Boris and Boris follows Dana. All three can see the other two people’s pointers when their participating tabs display the same readable record and comparison side. Eva can see their names in the header on that page. Her independent tab sends and receives zero group pointer positions. Anna’s second, independent tab has the same isolation and retains her ordinary editing permissions.

### 8.2. Navigation, history and editing

The follower tracks a person across their Maxitor tabs. The core sends the authorized page, public filters and historical context, including `at`, `from` and comparison mode. The frame applies the location to the panel. The page renders it without sending a navigation command back. If Dana enters a restricted section, Anna stays on her last accessible page with editing locked. Following resumes automatically when Dana returns to an accessible section.

A writable plugin registers its editor with the panel and checks the caller’s write permission in its backend. Before following, someone with unsaved changes can save, discard or cancel. After Follow succeeds, a write from that tab receives HTTP 403 with `following_read_only`. The same person may save from an independent tab with normal write access. **Take lead** transfers leadership of the group and allows the previous leader to recover a private draft later.

#### Selection and navigation

When Dana selects an anchored record, the core checks that both people can read it at the displayed moment. Anna sees its outline on her own page. A press draws two rings without activating anything in Anna's session. The frame also follows expanded branches, the sidebar and the time-scale legend. Anna's tree opens only branches that exist for her. Her own choices return when she stops following.

Existing panels can use `data-room-anchor` and ordinary `aria-selected` state. A legend can use a native `details` element named **Legend** or **Легенда**, or a button with that accessible label, `aria-expanded` and `aria-controls`. Mark a differently named disclosure with `data-follow-legend`. Its content stays in each person's own document. Custom drawings need a readable anchor or an equivalent local representation.

If Anna tries to open another section in the followed tab, the frame explains that she is following Dana. She can keep following, stop following and open the section, or use a separate tab. She can still move or zoom the view and return to Dana's latest frame without losing the link.

#### Live forms

The organization frame handles standard dialogs, menus and editable controls in a same-origin panel. For example, a follower can see a **New note** window, watch the leader type and erase a sentence, and see the window close. Opening a menu over that window adds a second layer. Closing the menu leaves the first window and its scroll position in place. The panel uses the leader’s original positions and dimensions in CSS pixels. A narrower viewer clips the right and bottom. The viewer receives a passive description of the visible controls and their layout. The frame never runs the plugin’s submit handler on behalf of a follower.

Use the panel’s `Dialog` or standard HTML and accessible names for ordinary forms. Installed builds participate through the same [window contract](../../specs/088-presence-following/contracts/panel.md#window-layout-v1). Custom surfaces can opt in with `data-follow-window` and mark short public captions with `data-follow-text`. Mark private content with `data-follow-private`. Use native password types and `autocomplete="one-time-code"` for authentication. The frame omits files, credentials and unverified prefilled text. Keep a record editor inside its `data-room-anchor` so the owner can enforce both readers’ access. The data owner supplies permissions for private records and semantic descriptions for custom drawings. Existing authorized card renderers take precedence over the generic preview.

### 8.3. Camera, pointers and cards

The shared canvas reports its centre, zoom and viewport dimensions in CSS pixels. Panning or zooming on the follower’s canvas detaches that camera while page and history changes keep following. **Return to the leader’s view** reattaches it. Each side of a comparison has its own camera.

A plugin marks a record with a stable `data-room-anchor`, such as `note:<id>`. The pointer position is a fraction of the record’s width and height. A point at `x = 0.25` and `y = 0.5` appears one quarter across and halfway down that record at the recipient’s own zoom. The core checks access to the record for the selected moment. The frame follows motion over the whole panel, including table edges and dialog fields. An off-screen point appears at the edge of the view. The panel renews a stationary position every four seconds. A point expires after ten seconds without a fresh report. The viewer’s own authorized data supplies shared card and tooltip contents.

| Panel sends | Frame sends | Purpose |
| --- | --- | --- |
| `panel.camera` | `panel.applyCamera` | Observe a local camera and apply the leader’s frame in the matching pane. |
| `panel.motion` | `panel.peers` | Report movement at a record and draw current positions for the private group. |
| `panel.card` | `panel.leaderCard` | Identify an eligible anchored card or tooltip to open locally. |

The organization frame owns the WebSocket. Plugins use the panel messages. The standalone graph viewer still supports its own room links. The installed graph viewer’s integration belongs to #77. [Presence contract](../../specs/088-presence-following/contracts/presence.md) · [Panel contract](../../specs/088-presence-following/contracts/panel.md)

## 9. The trust model

What isolation gives:

- a plugin with a bug, or broken into on the server, **reads and writes only its own version's schema** and does not touch, or even see, the data of the core or of other plugins;
- it has no passwords of other roles, no token signing key and no sessions of people: its container holds only its own environment file, and it cannot read another version's file or the core's processes;
- its Python dependencies do not break anyone else's;
- [removing an installation](#removing) erases the organization’s verified rows across all managed releases of that installation.

What isolation does not give — and this must be known when installing a plugin:

- **A plugin sees every organization on its version.** Inside its own schema organizations are separated by a condition in the query, not by the database: a plugin broken into reads the data it keeps for every organization that runs the same version. If that becomes unacceptable, the next step is row-level security (RLS) by `organization_id`.
- **A plugin's frontend acts on the person's behalf on the whole site.** One origin means a plugin's script in the browser can call any action of the core and of any plugin with the person's rights. That is the price of one sign-in without redirects. The right panel's `iframe` is from the same origin too and does not change this: it separates the frame's layout from the plugin, not rights.
- **A plugin can load the database.** Its role's connection limit restrains this but does not rule it out.

The conclusion: **a plugin is installed only if its author is trusted.** Isolation protects against bugs and limits writing, not against bad intent. That is why the details of a plugin on the page Settings → Plugins show its source and `sha256`, its tables, its schema and user, and its keys to the core.

## 10. The lifecycle

An organization’s administrator manages its plugins in **Settings → Plugins** at `/w/<code>/core/settings/plugins`. The core accepts changes to the installation. The installer deploys releases and resumes pending cleanup at startup and on its minute scan.

### The marketplace

A plugin of the marketplace is `listed` or `withdrawn`: withdrawn, it keeps working where it is installed, and nobody installs it anew. A version is `draft` until the installer checks it: it downloads the wheel (PyPI, a release on GitHub or GitLab, at most 50 MB within 60 seconds, only from those hosts), compares its `sha256`, keeps it in the wheel store by its hash, reads — never runs — its passport, `schema.yaml`, `navigation.yaml` and `foreign-keys.yaml`, and checks the core's range and that its `id` and `name` are free. Then it is `active`, or `rejected` with the reason. The operator adds a public version with `maxitor-plugin-installer add-version <purl> <sha256>`, or a wheel at hand with `add-wheel <file.whl>`.

A **private plugin** belongs to one organization and no other sees it. Its administrator adds it by the Package URL of a release that downloads without signing in, with its `sha256`, or by uploading the wheel — for a closed repository or any other source. Maxitor needs the source once and keeps no access token.

### Installing

```text
installing ──▶ enabled ⇄ disabled
     └──▶ failed ──Retry──▶ installing
              └────Drop───▶ removed

enabled or disabled ──Remove──▶ removing ──verified empty──▶ removed
```

A missing required plugin or incompatible prerequisite blocks the request. For each optional relationship, review the current connection and pages beside their proposed state. The administrator can cancel with no change. A stale confirmation requires a fresh preview. The installer rechecks the selection before activating a queued release. A failed attempt leaves the earlier selection intact. An organization can have at most one live installation per plugin.

**Drop** closes a failed attempt that never activated. Its entry remains in the installation history. **Disable** keeps the installation, its managed data and its protections for later use. **Remove** permanently erases managed business data and all its versions. The core retains the installation record.

### Reviewing event subscriptions

[Review incoming access](../extensions/events/index.md#review-incoming-access) before installing a subscriber. A wildcard includes future matching events from the named source. An ordinary subscription cannot grant access to the organization journal. Event Log needs separate approval for its exact wheel. Withdrawing approval closes access in connected views and requires a fresh review before the journal can reopen.

### Disabling and enabling

Open [event delivery](core-api.md#review-and-recover-an-event-subscription) from either plugin's details. One subscriber has one ordered queue per organization across all writers. A failed delivery holds up later positions in that queue. Other subscribers can progress. If a change would strand deliveries while the subscriber stays enabled, the administrator sees the affected count and the source at the head. A restart or an empty queue never confirms the change. Request a new preview and confirm it explicitly.

Disabling hides the plugin's sections and preserves its data. The core names any enabled consumer that requires this provider. An optional consumer stays enabled and loses only the affected features. Enabling a compatible release restores eligible connections. Old credentials remain stale even if the same version returns immediately.

### Removing

In **Settings → Plugins → Installed**, open **Details → Review removal** for an enabled or disabled installation. Check the organization, plugin, release and data coverage. For Notes in Alpha, type `notes` exactly and choose **Remove permanently**. You can cancel until the core accepts. The input and confirmation stay private to the administrator’s current writable tab. History, comparison and Follow views are read-only.

| What the review finds | What to do |
|---|---|
| A plugin requires this one | Wait for a queued installation or ongoing removal to finish. Remove each installed dependent first, including disabled ones. A failed or removed dependent no longer blocks. |
| An optional connection ends | Check which calls and pages disappear. Other plugins keep their own pages, records and saved results. |
| A protected link involves either endpoint | Detach it in the consumer and wait for confirmation. A reservation, pending release or uncertain outcome holds both endpoints. Use [reference recovery](protected-references.md) if needed. Links between surviving plugins remain in place. |
| A continuing subscriber would lose deliveries | Review delivery, including work behind the first event and attempts awaiting acknowledgement. Resolve the queue separately. Removal never skips an event for you. |
| The departing plugin is a subscriber | Review how many deliveries will close. Attempts already in progress may finish. Its authorization period and any journal approval it holds end on acceptance. Other subscribers keep their own approvals and results. |
| Storage or access cannot be verified | Keep the installation in place. Ask the operator to restore the missing evidence and review again. |

A refusal leaves the installation, grants and data unchanged. After resolving a blocker, start a fresh review. The core checks authority, the exact installation and the consequences again at confirmation. If the reply is lost, check **Installed** before taking any further action.

Once `removing` appears, access has ended and cleanup cannot be cancelled. The installer [erases managed data across releases](versioned-storage.md#permanent-removal-of-one-installation). In a mixed installation it clears only the Maxitor-managed part. Backups stay untouched and the plugin owner handles external data, including for a plugin with no managed tables.

**Removed** records the original requester and completion time. If the marketplace still offers the plugin, a new installation starts with empty managed storage. Old object links, open tabs and signed credentials cannot authorize access to it, even when the release and record keys are the same.

The core's upgrade passes the same compatibility check (section 3.3) against every installed plugin and refuses if one of them is incompatible with the new version. How an organization moves to another version of a plugin it runs is not decided yet.

## 11. The layout of a plugin's repository

```text
acme-maxitor-notes/
    pyproject.toml              # package metadata, maxitor.plugins and maxitor.installation_writes
    src/acme_notes/
        maxitor-plugin.yaml
        app.py
        schema.yaml
        foreign-keys.yaml
        navigation.yaml
        notes_domain.py
        organization_member.py
        organization_auth_coordinator.py
        membership.py
        entities/note_entity.py
        entities/note_change_entity.py        # one note in one person's draft, with its state and base
        entities/note_conflict_entity.py      # a change that meets someone else's publication
        entities/note_author_entity.py
        draft_rules.py                        # a change applies, drops or is a conflict: by value
        storage/notes_storage.py
        actions/add_note_action.py
        actions/list_item_notes_action.py
        actions/list_note_authors_action.py
        actions/edit_note_action.py
        actions/delete_note_action.py
        actions/revert_note_change_action.py
        actions/publish_notes_action.py
        actions/list_published_notes_action.py
        actions/list_note_draft_action.py
        history/list_note_history_action.py     # the milestones the time scale draws
        history/note_milestone_card_action.py   # one milestone's card
        build_graph.py
        _web/                   # the build of web/, not in git
    web/                        # the Next.js sources
        package.json            # depends on @maxitor/panel
        next.config.ts
        app/
            layout.tsx
            page.tsx
            [org]/items/[item_id]/page.tsx
    tests/
    CHANGELOG.md
```

## 12. Example: the plugin "Notes"

This example shows a small Notes plugin. The [published template](../../packages/maxitor-plugin-template/src/maxitor_notes/maxitor-plugin.yaml) also declares the events extension and protected note targets.

**1. The skeleton.**

```bash
maxitor plugin new notes --id io.github.acme.notes --package acme-maxitor-notes
```

Creates the tree of files of section 11, a passport with no dependencies, a `navigation.yaml` with one node, and `web/` with `@maxitor/panel` wired in.

**2. The passport.** Fill in `title`, `description`, `frontend.navigation`. There are no dependencies — only `requires.maxitor` — and no roles: the actions check the core's.

**3. The schema.** The tables, declared — the core builds each with its version table, the service fields and the indexes:

```yaml
# schema.yaml
schema: 1
tables:
  item:
    description: 'What notes are written on, like a folder: a title in one organization.'
    columns:
      title: {type: text, nullable: false, description: The item's title, unique among the organization's items now.}
    unique:
      - [title]
  note:
    description: A note on an item.
    columns:
      item_id: {type: uuid, nullable: false, description: The item the note is about.}
      writer_id: {type: uuid, nullable: false, description: The account of the member who wrote the note.}
      body: {type: text, nullable: false, description: The text of the note.}
    indexes:
      - [item_id]
    keys:
      - {columns: [item_id], table: item, references: [id]}
```

The key from a note to its item is a key inside the plugin, so it is in `schema.yaml`; the key to the core is not in `schema.yaml` — it is in `foreign-keys.yaml` (section 5.3):

```yaml
foreign_keys:
  - from: { table: note, columns: [organization_id, writer_id] }
    to:   { schema: core, table: user, columns: [organization_id, account_id] }
```

**4. The resource and the actions.** [AddNoteAction](../../packages/maxitor-plugin-template/src/maxitor_notes/actions/add_note_action.py) checks membership and access to the item. Its summary resolves the organization from the verified address. It includes the [installation check](#guarding-writes) as a declared dependency and passes its own transaction to the SDK.

```python
async with storage.write_transaction():
    await box.run(
        CheckInstallationWriteAction,
        CheckInstallationWriteParams(organization_id=UUID(organization_id)),
        {WRITE: storage},
    )
    changed_at = await storage.add_note_change(
        organization_id=organization_id,
        item_id=params.item_id,
        person_id=str(ctx.get(Ctx.User.user_id)),
        body=params.body,
        operation=type(self).__name__,
    )
```

The resource stores the draft and its version together. If the check refuses the request, the transaction rolls back. The action emits the event only after commit.

**5. Tree nodes.** In `navigation.yaml` — the section "Notes" in the root of the tree, under it the list node `item` whose instances come from the action `list_items`, and under every item its two pages: "Draft" (`page: /items/{item_id}`) and "Published" (`page: /items/{item_id}/published`), as in section 7.2 — the tree only. The page's controls and its history are its own (sections 7.8, 7.9): Draft gives the State filter and its changes, Published gives the Authors filter and reads its writers from the action `list_note_authors`. `maxitor plugin check` checks every `{item_id}` against the list node above it.

**The draft and its revisions.** An item's published notes change only when a revision is published: every edit, deletion and new note waits in the person's own draft, one versioned row per (person, note) in `note_change`, with its state and the published version it was made over. Publishing takes the whole draft as the item's next revision in one transaction and finds its conflicts by value — the published note no longer reads as the change's base, or is deleted — which the person overwrites or gives up for each note. Draft and Published are read at any moment from the version tables. The common data environment of bystrovmaxim/gnomon#106 grows this model: four states and a lifecycle of every record.

**6. The page.** It opens in the right panel at `/w/<organization>/notes/items/<id>?view=…&author=…&at=…`; everything that changes the view is in the address. The plugin's routes start with the organization: `app/[org]/items/[item_id]/page.tsx`.

```tsx
// web/app/[org]/items/[item_id]/page.tsx — a server component
import { momentFrom } from "@maxitor/panel";
import { read } from "../../notes/server";
import { DraftView } from "./DraftView";

export default async function ItemNotesPage({ params, searchParams }) {
  const { org, item_id } = await params;
  const query = await searchParams;                       // view, author, at
  const auth = (await headers()).get("authorization") ?? "";
  const url = new URL(`${process.env.MAXITOR_PLUGIN_API}/p/notes/api/${org}/items/${item_id}/notes`);
  url.searchParams.set("at", momentFrom(query));
  if (query.author) url.searchParams.set("author", query.author);
  const notes = await fetch(url, { headers: { authorization: auth } }).then((r) => r.json());

  const authors = await fetch(`${process.env.MAXITOR_PLUGIN_API}/p/notes/api/${org}/lists/list_note_authors?item_id=${item_id}`,
    { headers: { authorization: auth } }).then((r) => r.json());

  const filters = [{ title: "Authors", param: "author", rows: authors.entries.map((a) => ({ key: a.key, label: a.title })) }];
  const bar = [{ kind: "choice", param: "view", default: "cards", options: [
    { value: "cards", title: "Cards", icon: "cards" }, { value: "table", title: "Table", icon: "table" },
  ] }];
  return <NotesView org={org} itemId={item_id} notes={notes} filters={filters} bar={bar} />;
}
```

```tsx
// web/app/[org]/items/[item_id]/NotesView.tsx — a client component: the shell, the canvas, writing and now
"use client";
import { DataTable, Dialog, MaxitorCanvas, PanelPage, usePanelQuery } from "@maxitor/panel";

export function NotesView({ org, itemId, notes, filters, bar }) {
  const { view = "cards", at } = usePanelQuery();          // the shell writes ?view=; the page only reads it
  const fresh = useFresh(notes.map((n) => n.id), !at);     // panel.watermark: read again, mark a colleague's note new
  return (
    <PanelPage title="Notes" filters={filters} bar={bar} actions={[{ title: "New note", icon: "plus", onClick: openDialog }]}>
      {view === "table"
        ? <DataTable name="Notes" rows={notes} anchor={(n) => `note:${n.id}`} columns={columns} />   // whole on the canvas
        : <MaxitorCanvas bounds={grid}>{notes.map((n) => <NoteCard key={n.id} note={n} fresh={fresh.has(n.id)} />)}</MaxitorCanvas>}
      {writing ? <Dialog title="New note">…</Dialog> : null}
    </PanelPage>
  );
}
```

The shell draws the State filter on Draft and the Authors filter on Published, and writes `?state=`, `?author=` and `?view=` into the address; the page rebuilds from it. Every note lies on the canvas with its anchor `note:<id>`, so a pointer lands on it on every screen. "New note" opens the shell's `Dialog` — a sheet on a phone — and a card edits its change in place; Revert asks once. Publishing is a dialog with a title, a comment, an optional release and, when someone published over the draft's base, the conflict list: two marked sides for each note and the choice to overwrite or give up. Published is read only and marks what waits in the person's draft.

**7. Running it locally.**

```bash
maxitor dev --plugin .
```

Starts the core with an empty database, installs the plugin from its sources by the same steps as the installer (user, schema, tables from `schema.yaml`, keys, rights), runs the backend and `next dev` behind the gateway inside the core's frame. Sign in as the core's test user; a second signed-in user can select the first user in the header and choose Follow.

**8. Checking and building.**

```bash
maxitor plugin check . --core 4.28.0
maxitor plugin build . --core 4.28.0
uv build --wheel
```

Run these commands from the project root with Maxitor 4.28.0 installed. The check reads the project files. Use [`--core-wheel`](compatibility.md#check-another-build) to check another build and repeat `--extension` for each simulated release. The frontend build uses the installed core. The installer reviews the packaged wheel separately.

**9. Releasing.** To PyPI (`uv publish`) or attached to a GitHub release; in the second case the file's `sha256` goes into the dependency declarations of those who depend on the plugin.

**10. Installing** — `maxitor plugin install acme-maxitor-notes`, as in section 10.

## 13. Rules

1. A plugin is a Python package with the passport `maxitor-plugin.yaml` and the entry point `maxitor.plugins`.
2. `id` is unique in the world and never changes; `name` is unique in an installation, fits a schema name and does not change after the first release.
3. The version is `x.y.z` and equals the package's; the major version grows on a breaking change of tables, actions, roles or tree nodes.
4. Declare plugin dependencies in the passport with a PEP 440 range. Required entries need a source. Optional entries need the provider's exact short name.
5. The core is a node of the dependency graph with the `id` `maxitor`; an edge to it is checked the same way as an edge to a plugin.
6. One function, `maxitor_plugin_sdk.compat`, checks compatibility — on building, installing, upgrading, removing a plugin and on upgrading the core.
7. The plugin's `sdk` must appear in `plugin_sdk_majors`. An event declaration requires plugin format 5, 6 or 7, SDK 2 and a compatible events extension.
8. Tables, tree nodes, actions and roles are a contract: a breaking change of them raises the major version.
9. Required dependencies must be enabled for activation. Optional dependencies can connect later.
10. Refuse cycles in the proposed active connections before changing the selection.
11. A plugin does not import another plugin's code and does not read its tables: it calls its actions through the gateway.
12. A plugin's backend and frontend run in unprivileged Docker containers of their own version, with limits and a network of their own; Python runs in the version's own image.
13. A plugin's data is in its version's schema `<name>_<x>_<y>_<z>` of the shared database, under its version's user `plg_<name>_<x>_<y>_<z>`, which reads and writes only that schema; a plugin without a `database` section gets neither a schema nor a user.
14. A plugin carries no SQL and no migrations: it declares its tables in `schema.yaml`, and the core builds every table except the mechanics with its version table.
15. A database plugin uses the [core functions](#54-what-a-plugin-needs-of-the-core) for time, membership and write admission. It calls other services through the [core API](core-api.md).
16. Only the installer's process holds the password of `maxitor_installer`; the core's web process never does.
17. A key to the core is only `RESTRICT`, only by a declaration in `foreign-keys.yaml`, only to what the core offers; the installer creates it. Keys to other plugins are refused.
18. A transaction does not cross schemas of different owners; a change in two schemas is two changes glued by an action.
19. A plugin works with the database through its own resource and with the outside world through AOA actions.
20. A plugin's frontend is a Next.js application with `basePath: /p/<name>` on `@maxitor/panel`; its pages are shown only in the right panel.
21. A plugin accepts only the core's token with `EdDSA`, checked by the core's JWKS, with its own `id` in `aud`; it does not see the person's session, and it declares no roles of its own: it works with `member`, `administrator` and `service`.
22. Only the core draws the frame — the tree, the row, the panel's look; a plugin only adds nodes to the tree by a declaration in `navigation.yaml`.
23. A plugin can attach a node to the root, the core or a direct dependency. An unavailable optional target hides its branch.
24. Everything a person sees on a page is in the panel address; a page builds its view from its address only.
25. Inside the panel a plugin creates no history entries and does not answer `panel.location` with `panel.navigate`.
26. The moment is the address parameter `at`; it never passes through `Date`.
27. The organization is the first segment of every address; the gateway checks the person's membership in it, an organization-scoped action checks it again in its `@access_decide`, and every query is bound to it.
28. Access is split three ways: the role in `@check_roles`, the organization and the object in one `@access_decide`, the work in aspects.
29. The core frame owns presence. Participating tabs exchange authorized public navigation, and pointers use fractions within readable anchors.
30. A plugin has no canvas of its own: moving, zooming, the field and the camera come from the core's `<MaxitorCanvas>`, one for every plugin.
31. A page's controls — filters, layer pills, the bottom bar's sections, its actions — are given by the page to the shell of `@maxitor/panel`, which draws them in the same places for every plugin; each is an address parameter; the core's names are refused; `maxitor-plugin-check` keeps the shell's boundary.
32. Colours and sizes come from `@maxitor/tokens` and the core's palette; no code has numbers of its own.

## 14. What the tests check

Code breaks — a test catches it, each of these:

1. a passport with an unknown field, a wrong `name` or a version other than the package's fails the check;
2. a missing required dependency blocks installation while a missing optional provider allows independent use,
3. a cycle `a → b → a` and depending on oneself are refused, and the cycle is named;
4. a version's user cannot read, write or create anything outside its schema, and `maxitor_core` cannot create a schema or a role;
5. the plain password of a version's user reaches no statement of the database, only its environment file;
6. a `schema.yaml` with an unsafe name or an unknown type is refused before any SQL, and a deploy cut off at any step leaves nothing;
7. a `foreign-keys.yaml` with a quote, a dot or a `;` in a name, with a target outside the core, with a `_versions` table or with mismatched types is refused before any SQL;
8. a key to the core needs no right of the version's user, and a key to a dependency is refused;
9. the plugin's backend refuses a token with someone else's `aud`, with `HS256`, or expired;
10. the session cookie does not reach the plugin's process;
11. a call through the gateway into a plugin that is not a direct dependency is refused;
12. removal erases only the selected installation’s managed records and versions. Other organizations retain access and the core keeps the installation history.
13. a `navigation.yaml` with `attach` to a plugin that is not a dependency, an undefined `{parameter}`, a repeated `key` in a scope or equal `page` templates fails the tree build, and the operation is undone;
14. a plugin's node cannot hide, rename or move a node of the core: the schema lets no such field through;
15. a list that does not answer in one plugin does not break the rest of the tree;
16. a `/w/...` address opened again gives the same organization, view, node in the tree and moment;
17. ten switches of the mode give exactly ten history entries, and Back returns them one by one;
18. `/p/<name>/<organization>/...` opened outside the panel is redirected to `/w/<organization>/<name>/...`;
19. a following tab receives the leader’s authorized location and applies it without echoing a navigation command;
20. public filters and the historical moment follow the leader while private editor state stays in the original tab;
21. the core relays a pointer from a plugin's page with the participant it assigned itself, and only to participating tabs in the same group with access to the record on that page;
22. a `postMessage` from another origin or of an unknown shape is dropped;
23. a write of the panel router that changes `at`, `mode`, `from` or a `_…` name is refused, and so is a page that steps out of the shell (`maxitor-plugin-check`);
24. a change of a control writes its parameter into the address and one history entry, and the default value does not get into the address;
25. a gesture on the canvas of two different plugins moves and zooms them alike: the handler is one;
26. a plugin whose `navigation` format is not in the core's `reads`, or whose `requires.maxitor` does not include the core's version, is not installed, and the refusal names both versions;
27. two plugins that need incompatible ranges of a third are not installed together, and the refusal names both requirements;
28. upgrades must satisfy dependent version ranges. Removal waits for all required dependents, protected links and deliveries that would lose authorization.
29. a plugin with an SDK of another major version than the core's is not enabled;
30. the installer, `maxitor plugin check` and the core's upgrade give the same answer on the same set: the function is one;
31. a request to an organization the person does not belong to is answered `404` by the gateway and reaches no action; the same call made straight to a plugin's backend is refused by its `@access_decide` with `FORBIDDEN_OBJECT`, and no aspect runs;
32. an organization in a request body never replaces the organization of the address.

## 15. What changes in the constitution

Rule 56 already says it (1.7.0): the session token stays `HS256`, a token one service issues for another is signed with `EdDSA` and checked by the issuer's JWKS. Proposals to the maintainer, not edits:

- a new section "Maxitor plugins" — the rules of section 13 of this document, including the core's contract and the rule of the major version (section 3.4);
- rule 24 does not change but gains an example: a plugin's schema is a resource of its own, and a transaction between resources is impossible by the way roles are set up.

## Open questions

- The extension point "may this be deleted" and the other points through which the core asks plugins.
- Row-level security (RLS) by `organization_id` to reinforce the filters inside a shared plugin version.
- A plugin catalog: where to find plugins and who signs their releases.
