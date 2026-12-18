# Install and verify the drawing library

[Overview](../README.md) · [API](api.md) · [Maxitor page](maxitor.md) · [Add a family](adding-a-diagram.md)

## Pick the right starting point

To try the diagrams as a user, go straight to [the demo](#install-from-the-marketplace). To integrate the library, start with the [five inputs](examples/families.tsx) and a reader for your own authorized source. To change the renderer, work in the repository with its lockfiles and tests.

The library ships TypeScript, styles and layout code. Maxitor supplies the authorized diagram data. A raw graph file on a static website is outside this release. Neither example needs a second viewer server.

## Prepare a clean checkout

Use a checkout containing the two fixture commits and the pinned AOA submodule. Keep the sibling packages `maxitor-tokens` and `maxitor-panel` beside `gnomon-graph-viewer`. The local file dependencies and the test fixture make the source tree the installation unit for development. The npm archive includes the guide and runnable example sources. npm omits the development lockfile. Keep the checkout for reproducible installs, fixtures and browser tests.

| Tested part | Versions |
| --- | --- |
| Library source and tests | Node 22.23.1, npm 11.11.1, TypeScript 5.9.3, React and React DOM 19.2.6, Vitest 4.1.12 |
| Existing viewer | Vite 6.4.2, React 19.2.6, TypeScript 5.7.3 |
| Diagrams A and B | Plugin wheels 1.0.5, Next.js 16.4.6, React 19.3.1 and panel 0.18.0 |
| Maxitor 4.24.0 | Viewer 1.31.0, core web 1.22.1 and tokens 0.6.0 |
| Repository checks | Python 3.12, uv, Playwright 1.64.1 and its Chromium build. Docker and a local PostgreSQL 16 stand for installed checks. |

The renderer and example locks record the local tokens package as 0.5.2 at the time of their original builds. These are local file references. A clean install in this checkout resolves 0.6.0. Maxitor supplies its own tokens and panel packages during plugin installation. The tokens source used in the diagram tests is unchanged. Keep the reviewed locks with their releases.

Run from the repository root. The guide check itself needs no running database, browser or network once dependencies are installed.

```sh
git submodule update --init --recursive
uv sync --frozen --all-extras --all-packages
(cd packages/gnomon-graph-viewer && npm ci --ignore-scripts)
.venv/bin/python tests/shared_diagrams/check-diagrams.py guide
```

The command checks the reference and links, packs the library into a temporary directory, type-checks the examples and executes them against the packed sources. It also exercises the invitation lifecycle and region tests. A successful run ends with `Guide verified`.

### Expected results

[Family inputs](examples/families.tsx) supply a scope for each view. [Two regions](examples/interactions.tsx) use the panel's moment, camera and selection. The [executable checks](examples/guide.test.tsx) read the same captured B graph as the two plugins from `tests/shared_diagrams/resources/diagrams.json.gz`. Their small in-memory reader serves only the listed test requests. Use a server-authorized reader in a real page.

| Example | Expected result |
| --- | --- |
| reads the five families at Now | B has 8 map areas, 7 ERD domain slices, 119 actions and 97 events. The five invitation states are sent, accepted, declined, withdrawn and expired. |
| keeps the same ordered pair in both panes | Choosing B as before and A as after preserves B → A on both sides. |
| rejects invalid input before reading | A negative generation displays “Invalid diagram input” and makes zero reads. |
| stops the denied region and keeps its neighbour usable | A 403 aborts the left region with retry disabled. The right one still returns 97 events. |
| retries a resource failure in place | The first attempt reports a retryable resource failure. Restoring the resource returns a ready map. |
| applies Follow without echo and ignores input after release | The received frame moves to (18, 22) at zoom 1.5 once. The notices are selected, bounds at 720 × 480 and cleared. Late input does nothing. |

These checks cover the data and callback contract in jsdom. Use the installed checks for browser rendering, real resizing, selection, camera projection and collaboration.

## Connect the existing viewer

The viewer's `packages/maxitor/maxitor-web/client/package.json` resolves the local source package. Its Vite config preserves symlinks, shares React, Emotion, MUI and its icon modules and runs the [release check](../scripts/release.mjs) against `client/renderer.lock.json`. Keep the drawing sources and tokens available to the build. From the repository root run the following.

```sh
(cd packages/maxitor/maxitor-web/client && npm ci && npm run build)
```

Expect the production bundle and worker assets. Open an existing saved diagram link with the same host and revisions. Check that the scope, order, navigation tree and controls survive. The client adapter `client/src/api/diagramReader.ts` captures the source pair and maps all read operations to the existing APIs. Keep the host's router, permissions, room and history bindings. Details are in [Maxitor integration](maxitor.md).

## Install from the marketplace

Use a disposable local stand with its own ports, state, local mail and database. If one is running, reuse its URL and outbox. Start a new one only when its targets are unused. From the repository root on a fresh stand run the following.

```sh
bash scripts/core-stand.sh up
```

1. Open [local Maxitor](http://localhost:3000) or the configured local address. As an organization administrator open **Plugins → Marketplace**. Both **Diagrams A** and **Diagrams B** should offer installation. The demo catalog publishes them separately. Neither starts enabled. They are temporary test plugins excluded from the production catalog.
2. Install A alone. Open **Domains → OrganizationDomain** and select the invitation lifecycle, entity view, use cases and events. Open the map under **Applications**. Expect the ordinary tree, filters and one bottom toolbar. Check hover and click a field, then click empty space.
3. Install B independently. As a member open both plugins, change the revision with Now and compare the same field in Diff and Side by side. For the opposite installation order, install B first in a fresh organization.
4. Follow another member while they pan and resize. Stop Follow and pan independently. See the [operator checks](maxitor.md#follow-and-resize) for what to observe.

For automated checks install the locked browser dependencies. Set `MAXITOR_STAND_URL` to the loopback origin and `MAXITOR_STAND_OUTBOX` to the absolute path of the running stand's local mail directory. The default outbox is `.core-stand/outbox` under that checkout. Each command uses temporary browser sessions and creates disposable accounts and organizations. Never point these commands at production.

```sh
(cd packages/maxitor/maxitor-core/web && npm ci --ignore-scripts && npx playwright install chromium)
export MAXITOR_STAND_URL=http://localhost:3000
.venv/bin/python tests/shared_diagrams/check-diagrams.py plugins
.venv/bin/python tests/shared_diagrams/check-diagrams.py follow
.venv/bin/python tests/shared_diagrams/check-diagrams.py isolation --cycles 20
```

Expect separate A and B installations, all five views, retry and denial checks, successful Follow, reconnect and Stop, then 20 cycles returning to the baseline worker and observer counts.

## Change one consumer

The [release manifest](../release.json) lists the source and asset hashes. Each consumer keeps its own reviewed `renderer.lock.json` outside that source directory. It fixes the name `gnomon-graph-viewer`, contract 1, exact version and SHA-256. A compatible API major alone cannot approve new bytes.

| Build | Version | SHA-256 |
| --- | --- | --- |
| R1 in the viewer and the two demo packages | 1.0.7 | `7414cc7039bfd36aaba7498a479b08c3ab4a01ee01309b8170f7c8ee84ded3a0` |
| R2 for the independent build exercise only | 1.0.8 | `eb2bf5353347f4d8eca8922c2a8b7428ee12402249111522bde5df9d5e82db2e` |

From the repository root verify the existing pin and reproduce the version change with Docker and Chromium available. Choose an empty output directory. The runner builds both wheels by default. To repeat with reviewed wheels append `--wheels` and a directory containing the approved pair.

```sh
node packages/gnomon-graph-viewer/scripts/release.mjs --check packages/maxitor/maxitor-web/client/renderer.lock.json
.venv/bin/python tests/shared_diagrams/check-diagrams.py library-versions --out "$(mktemp -d)"
```

Expect `Verified R1/R1, R2/R1 and R1/R1`. The test builds B once. A temporary R2 adds a detectable ERD attribute in A. The two graph revisions yield twelve screenshots, six matching images per revision within the run. The installed plugins and database remain untouched by this build comparison.

For an actual migration, save the old approved sources, frontend lock and renderer pin. Check changed types, read permissions, settings, assets and saved links. Adapt the reader and host before adopting an incompatible contract. Choose the exact reviewed release, then follow the host's build path.

- In the viewer, resolve the intended package from its locked input, review the external pin and build with Vite.
- In a plugin, stage only the files listed in the release plus the manifest under `web/vendor/gnomon-graph-viewer`. Keep runtime dependencies at the frontend root with its own lock. Verify with the trusted checker using `--check <external-pin> <staged-directory>`. The plugin imports the staged entries by relative path. Build a fresh wheel, check its separate checksum and keep normal catalog review and installation in place.

To restore an earlier renderer, restore that consumer's verified source tree, dependencies and external pin together. Rebuild it and reopen both saved revisions. Check the release identity in the output. A published plugin version keeps its original bytes. Ship a fresh plugin version when a published package must change. A second plugin can continue using its current build.
