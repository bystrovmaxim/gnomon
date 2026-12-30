# Verification guide · Maxitor design system

[Plan](plan.md) · [Catalog behavior](contracts/catalog.md) · [Review rules](contracts/review.md) · [Success criteria](spec.md#measurable-outcomes)

Run the commands in Bash from the repository root. For the completed walkthrough and the checked versions see [verification](verification.md#source-decision-and-runner-checks).

## Prepare a disposable checkout

Use Node 22, npm, Python 3.12 with uv, Docker and the pinned AOA submodule. Use a disposable checkout, local mail and unused loopback ports. Keep other stands, shared databases and the maintainer's demo separate. Start each terminal without inherited Maxitor settings.

```sh
git submodule update --init --recursive
uv sync --frozen --all-extras --all-packages
export WEB=packages/maxitor/maxitor-core/web
(cd "$WEB" && npm ci && npx playwright install chromium)
```

Read the web package instructions and the installed Next.js guide before implementation. Refresh copied siblings with `(cd "$WEB" && npm ci)` after changes. Run only the checks for the current phase. CI owns the closing run.

## 1. Inventory and source agreement

```sh
node scripts/sync-status-disks.mjs
node scripts/sync-mockup-icons.mjs
node packages/gnomon-graph-viewer/scripts/release.mjs --check packages/maxitor/maxitor-web/client/renderer.lock.json
```

Expect unchanged files and a matching viewer release. Walk the running frame, time controls, panel, tokens, viewer and shared renderer. Reconcile each source and consumer with the six groups and five families. For T005 use the [Notes setup](#3-reproduce-and-correct-discrepancies) to map each scenario to its data and applicable sizes. Record the baseline revision, verified differences and inventory links in [#123](https://github.com/bystrovmaxim/gnomon/issues/123).

## 2. Catalog approval and focused tests

If the catalog needs a new control before its host exists, first obtain approval for the isolated proposal. Register an `exampleId` and mount its production binding with sample data in an isolated component test. Exercise both sizes, document usage and record passing tests before T012. Reuse that binding and ID in the finished catalog.

Show the interactive proposal on both sizes, including both entry points, all groups, the phone drawer, keyboard and sheets. Before implementation record the maintainer's explicit chat decision in [the specification](spec.md) under `## Design approval`. Use a fenced JSON array with one record per [reviewed pair](contracts/review.md#reviewed-revision), containing `subject`, `stage`, `stateId`, `viewport`, `revision`, `decision` and `date`. Review the component, consuming screen and running catalog separately.

### Prepare the local database

In terminal A start the [stand](../../scripts/core-stand.sh) once to create an isolated PostgreSQL 16 database, run migrations and generate local keys. Wait for [sign-in](http://localhost:3000/) to load, then press Ctrl+C. This stops the API and `next dev` and leaves the database running.

```sh
export MAXITOR_STAND_CONTAINER="maxitor-design-web-$(date +%s)-$$"
export MAXITOR_STAND_DB_PORT=55524 MAXITOR_STAND_API_PORT=8124 MAXITOR_STAND_WEB_PORT=3000
export MAXITOR_STAND_MAIL=outbox
bash scripts/core-stand.sh up
```

### Check the production build

In terminal A set the API address before building so Next's rewrites and the running server use the same backend. The start script serves port 3000.

```sh
export WEB=packages/maxitor/maxitor-core/web
export MAXITOR_CORE_API=http://127.0.0.1:8124 MAXITOR_PUBLIC_URL=http://localhost:3000
node packages/gnomon-graph-viewer/scripts/release.mjs --check "$WEB/renderer.lock.json"
node --experimental-strip-types --test "$WEB"/tests/design-system*.test.ts
node "$WEB/scripts/check-tokens.mjs"
(cd "$WEB" && npm run typecheck && npm run build && npm run start -- -H 127.0.0.1)
```

Expect one binding per example, complete coverage and resolved assets. In the proxy harness test GET and HEAD with no cookie, a current session and a session due for renewal. Cover the index, iframe, direct example and an unknown ID. Include the React Server Component (RSC) reads that `router.replace` issues when the iframe filter or host moment changes. Assert zero backend renewal calls and zero session cookie changes. Verify normal renewal on a protected page with the same eligible session. Check that headers and query strings cannot extend the exception. Preserve existing behavior for other methods, malformed paths and private gateway routes.

With the API still stopped, open [the local catalog](http://localhost:3000/design-system) in a fresh browser. Try a filter with no results, clear it, open a card and exercise each diagram. Verify a single canvas per content region for both sizes, including foundation tokens, empty results and tables. Pan and zoom the content while keeping the shell controls stationary. No account or installed plugin is required.

Keep `next start` running. In terminal B start only the real core API against the database prepared above.

```sh
export MAXITOR_CORE_DSN=postgresql://maxitor_core:core-local@127.0.0.1:55524/maxitor
export MAXITOR_PUBLIC_URL=http://localhost:3000 MAXITOR_MAIL_OUTBOX="$PWD/.core-stand/outbox"
export MAXITOR_SESSION_SECRET="$(cat .core-stand/secret)"
export MAXITOR_GATEWAY_KEY_FILE="$PWD/.core-stand/gateway-key.pem"
.venv/bin/maxitor-core serve --host 127.0.0.1 --port 8124
```

In terminal C check the API through the web server, then run T018. It creates a disposable account and organization.

```sh
export WEB=packages/maxitor/maxitor-core/web
curl -fsS http://localhost:3000/api/v1/sign-in/options
MAXITOR_STAND_URL=http://localhost:3000 MAXITOR_STAND_OUTBOX="$PWD/.core-stand/outbox" \
  node "$WEB/scripts/design-system-diagrams.mjs"
```

With cold browser caches verify zero diagram worker and fixture downloads on sign-in, a regular signed-in workspace and the catalog index. Select the ERD and verify the layout worker and fixture load. Leave the example and confirm its workers, listeners and timers are gone.

### Compare both entry points

Use the [account and invitation steps](../../docs/how-to/run-the-core-locally.md#what-you-can-try) on each origin in separate browser contexts. Try the documentation link anonymously and signed in. Check the avatar menu before organization selection, as a member and as an administrator. On desktop and phone exercise long menus, Tab, Escape, Back, deep links, dismiss and reset. Change a filter inside the example frame and the moment in its host. Verify identical sample states, no access to stored preferences, no live data calls or sockets from examples and unchanged organization records.

Finish the local checks first. Stop A and B with Ctrl+C, run `bash scripts/core-stand.sh down` in A and close both terminals. Use fresh terminals for the second origin. Only one development server can use this checkout at a time.

### Start a fresh Notes stand

For each baseline, corrected build and pushed commit use a new container name. A stopped database retains published wheels and completed builds, even for a new organization. Refresh copied packages first. Use the events profile to make Notes available.

```sh
export MAXITOR_STAND_CONTAINER="notes123-$(date +%s)-$$"
export MAXITOR_STAND_DB_PORT=55523 MAXITOR_STAND_API_PORT=8123 MAXITOR_STAND_WEB_PORT=3123
export MAXITOR_STAND_MAIL=outbox
mkdir -p .core-stand
printf '%s\n' "$MAXITOR_STAND_CONTAINER" > .core-stand/design-container
bash scripts/core-stand.sh events
```

Repeat the entry checks at [the stand catalog](http://localhost:3123/design-system) once it exists. Compare each [diagram context](contracts/catalog.md#diagram-contexts) in `DiagramPanel` with its running host. Exercise viewer-specific controls separately in `Diagram`. On the viewer map switch off Entity while EntityField remains on. Open `HiddenMark` to see the cause and choose **Show Entity**. Verify the field reappears. Check the corresponding panel filter against its own production behavior.

Use a disposable organization for Notes. Compare the filter example below at matching widths. Show the working catalog to the maintainer on both sizes and record separate `running` decisions for the delivered pairs.

## 3. Reproduce and correct discrepancies

Before T032 use the [fresh Notes stand](#start-a-fresh-notes-stand). As an administrator install Notes from **Settings → Plugins → Marketplace** and wait for its page to open. Verify the build in a second terminal. Repeat after relevant corrections and on the pushed commit.

```sh
stand=$(cat .core-stand/design-container)
build=$(docker exec "$stand" psql -X -U maxitor_installer -d maxitor -Atc "
  SELECT v.schema_name, v.sha256, b.core_version, b.image
  FROM plugins.plugin_version v JOIN plugins.plugin p ON p.id=v.plugin_id
  JOIN plugins.plugin_build b ON b.plugin_version_id=v.id
  WHERE p.name='notes' AND v.deployed_at IS NOT NULL AND b.state='built'")
printf '%s\n' "$build"
diff -qr packages/maxitor-plugin-template/web/app ".core-stand/builds/${build%%|*}/wheel-source/app"
diff -qr packages/maxitor-panel/src .core-stand/builds/builder-image/lib/maxitor-panel/src
docker image inspect --format '{{.Id}}' "${build##*|}"
docker container inspect --format '{{.Image}}' "maxitor-$stand-${build%%|*}-frontend"
```

Require one build, both comparisons clean and matching image IDs. Record the wheel digest, core version and image ID. Discard results from a stale build.

Run the browser checks from the repository root in the second terminal. The suite creates its own users and installs Notes from the marketplace in a fresh organization. Set the optional evidence directory outside the checkout to retain screenshots of the installed plugin. Keep the same stand URL and outbox as the launch terminal.

```sh
MAXITOR_STAND_URL=http://localhost:3123 MAXITOR_STAND_OUTBOX="$PWD/.core-stand/outbox" \
  MAXITOR_DESIGN_EVIDENCE="$(mktemp -d)" \
  node packages/maxitor/maxitor-core/web/scripts/check-core.mjs --design-system
```

For a focused retry append one group name (`access`, `canvas`, `diagrams`, `backgrounds`, `placement`, `mockup` or `notes`). Use the full command for acceptance. The following manual steps describe the same Notes history.

1. Use separate sessions for Anna, Ilya and Olga in one organization. Create two Notes items. On each item replay the [Notes mockup](../084-notes-draft-published/mockup/index.html) operations in `REV` through v6 and Anna's `DRAFT0` edits in order. Map sample IDs and times to real IDs and server timestamps. For `4.3` and `4.4` use the interval after drafting p6 and before publishing v6. For `4.2` and `4.9–4.12` use the point between the second and third draft edits.
2. On the first item publish Anna's draft directly as v7 for `3.1–3.2`. On the second publish Olga's `V7` first. Check the three conflicts, compare v6 with v7, then resolve with `RACE_CHOICE` and publish v8. Recreate the starting state on fresh items for destructive cases and reuse this sequence in T036.
3. For `1.3` revert the only new note. In both the catalog and Draft leave only **New** selected. Expect its sign to remain and **Nothing to show** to appear. Restore all states and verify the changed and deleted notes return.

Check all 36 named screens, including `4.1a`, the six phone screens and phone variants such as `#4.6-phone`. Follow extra paths through nested frames, menus, sheets and dialogs. Compare the mockup, catalog and running control at matching data, zoom, mode, focus and size (1360 × 840 or 375 × 812). Cover long content and applicable empty, loading, error, denied and read-only states. Fail on any missing applicable state and size pair. Explain each exclusion.

Verify status and tree icons, absent filter categories, phone focus return, action and stepper placement, computed styles and the moving dot field. Pan and zoom beside a second view. Its camera and frame stay fixed. A non-canvas page retains its background. Record each difference, correction and consumer regression result. Renew approval for each affected pair. After each run stop the stand with Ctrl+C and run `bash scripts/core-stand.sh down` in its launch terminal.

## 4. Exercise the author and reviewer paths

In each supported integration use a fresh session per request. Try “Design a page to assign an owner”, “Implement the approved owner screen” and “Review the owner page against our existing controls”. Expect matching guidance and the same catalog entries without naming a skill. Implementation must check the recorded approval before editing code. Repeat manually from a clean checkout.

Exercise reuse, composition and a missing behavior in disposable fixtures. Check the declined and accepted paths. Record each required test command under `## Test evidence` in `verification.md` as part of a fenced JSON array with `subject`, `testedRevision`, `command` and `result`. Require `passed` for the [current tested inputs](contracts/review.md#tested-revision). Only then use the approved, registered and documented element in two separately reviewed mockups. Keep simulated decisions in the fixtures.

Verify the tutorial excerpts, links and responsibilities after the guide changes.

```sh
uv run --frozen --extra dev pytest tests/scripts/test_tutorial_quotes.py tests/scripts/test_plugin_core_api.py
```

## 5. Verify enforcement and release evidence

The [review command](../../scripts/check-design-system.mjs) uses Git and Node 22 built-ins. It also works before installing the application. Fetch the actual target branch and its history, then run from the repository root. The PR job uses the same command with the base commit and the proposed head, including for changes confined to a mockup or documentation.

```sh
node scripts/check-design-system.mjs --base origin/main
node --test tests/scripts/design-system*.test.mjs
uv run --frozen --extra dev pytest tests/scripts/test_check_run.py
```

Introduce one defect at a time in disposable inputs. Expect the intended check alone to fail for its stated reason. Restore and confirm the corrected result.

| Mutation | Evidence |
| --- | --- |
| Stale generated block, private icon, missing sign | Source check names the file and approved source. The rendered filter also shows the correct SVG after repair. |
| Second dot field, stationary canvas dots, leaked selector or obscured button | The relevant camera, computed-style or visual comparison catches it. Record the affected surface and viewport. |
| Unknown shared control or variant, removed entry or missing test | Registration or admission fails. A local arrangement of approved parts remains valid. |
| Missing decision, declined component in use, changed preview, uncovered phone pair, deleted scope | The report identifies the subject and affected pairs even on a mockup-only or specification-only change. Ordinary prose preserves existing decisions. |
| Add a phone case to an approved desktop example | Only that new pair needs approval. Covering it clears the finding. Changing a shared style reopens every dependent pair. |
| Change the implementation, example binding, fixture or test separately with the preview fixed | The prior test result becomes stale. Rerun the affected command and record the new tested revision. |

Before the final documentation and changelog, record phase results, versions, coverage, controlled failures, repairs, approval links and outstanding decisions in `verification.md`. Mark pushed-commit evidence pending.

Immediately after each authorized push run `bash scripts/check_before_pr.sh` on the clean pushed commit alongside CI. Start a [fresh Notes stand](#start-a-fresh-notes-stand) from the same commit. In another terminal run the functional checks.

```sh
export MAXITOR_STAND_URL=http://localhost:3123
export MAXITOR_STAND_OUTBOX="$PWD/.core-stand/outbox"
node packages/maxitor/maxitor-core/web/scripts/check-core.mjs --design-system
```

Expect disposable accounts, both entry points, demo isolation, the Notes comparisons and all five diagram families. Verify the [installed build](#3-reproduce-and-correct-discrepancies) before stopping the stand. This stand uses `next dev`. Keep the production loading measurements from T018 separate. Record the exact SHA, browser receipt and separate stand report only on the PR. Leave the pushed checkout clean.
