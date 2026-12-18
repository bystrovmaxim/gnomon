# Validation walkthrough · Shared diagrams

[Plan](plan.md) · [Expected evidence](contracts/verification.md)

This guide defines the acceptance run for implementation. Steps 1 through 5 cover the reference, the existing viewer and the two test plugins. See the [measured results and performance exception](verification.md) for the completed five pairs. Step 6 verifies the distributed guide.

## 1. Prepare the reference in a clean checkout

Use the pinned AOA submodule, Python 3.12 or newer, uv, Node 22 with npm, Graphviz with `sfdp`, and the project's Playwright builds. Keep the production browser profile and hardware fixed. Use Docker with the normal Maxitor builder and PostgreSQL 16 for plugin checks. Use local test accounts only.

```bash
git rev-parse HEAD
git submodule update --init --recursive
uv sync --frozen --all-extras --all-packages
(
  cd packages/maxitor/maxitor-web/client
  npm ci
  npx playwright install chromium firefox webkit
  npm run build
)
```

The reference commit is `fa21a9d12b94da10728a43197df5d06fb941beff`. Verify the [two pinned graphs](contracts/fixtures.md) in a checkout containing their history. These commands read the exact git objects without changing the working tree.

```bash
git show ed08652af9b75876c76ade18638f2253a3070126:packages/maxitor/maxitor-web/graph.json | shasum -a 256
git show a438beaa427d452da370222c35a4da4901ad451b:packages/maxitor/maxitor-web/graph.json | shasum -a 256
```

Expect hashes beginning `ffea872f` and `cffe7191` respectively. Require the full digests in the manifest. From the feature checkout use the test runner with the untouched reference source. It owns the temporary port, viewer server and production preview it starts. Freeze the conditions and statistic for each operation before capture.

```bash
export DIAGRAM_EVIDENCE="$(mktemp -d)"
python3 tests/shared_diagrams/check-diagrams.py baseline --ref fa21a9d12b94da10728a43197df5d06fb941beff --out "$DIAGRAM_EVIDENCE"
```

Save the output path, hashes, screenshots, traces and existing gaps before extraction. Do not substitute a development build or a different graph after recording.

## 2. Check the existing viewer

During phase 2 repeat only the relevant reference journey after each move, beginning with the invitation lifecycle. Use the full comparison and the five matched pairs in phase 5. A focused phase 2 check uses an empty output folder and a subset of the original journeys.

```bash
python3 tests/shared_diagrams/check-diagrams.py viewer --reference "$DIAGRAM_EVIDENCE" --out "$(mktemp -d)" \
  --engine chromium --view status system events map logical-gv-dot-lr physical-gv-fdp
```

The command reports differences with a nonzero exit. Inspect `comparison.json`, the changed records and each `.diff.png` alongside the two originals. Preserve the reference. For the full verification run use the commands below.

```bash
python3 tests/shared_diagrams/check-diagrams.py viewer --reference "$DIAGRAM_EVIDENCE"
python3 tests/shared_diagrams/check-diagrams.py measure --reference "$DIAGRAM_EVIDENCE" --pairs 5
```

Open the recorded address and reload. Find `OrganizationDomain`, zoom into the map and switch a filter. In the ERD open `InvitationCoreEntity` and select `invited_by`, `accepted_user` and `decided_by` separately. Fold and reopen a frame. Find `AccountRole` and `AcceptInvitationAction`, follow `sent` to `accepted` and expand `InvitationAcceptedEvent`. Compare One, Diff and split on a wide and a narrow screen. Check the controlled rename separately.

For `InvitationAcceptedEvent`, verify the same five fields in both revisions — `account_id`, `invitation_id`, `is_admin`, `organization_id` and `user_id`. Diff marks the event as changed. In the `graph_compare` result for A → B, check the four additions under the event node's `properties` — `organization`, `pairs`, `payload` and `qualified_name`. All five field nodes remain unchanged.

Expect all [viewer and timing gates](contracts/verification.md) to pass individually. Inspect every changed image. Stop the temporary viewer and deny requests to it for the plugin exercises.

Keep the machine on AC power and let the browser comparison finish before starting the measurements. Set `--out` to a new directory to choose where the runner writes the results. Each of five pairs runs the original and the candidate with separate cold caches. The candidate goes first in pairs 2 and 4. Inspect `protocol.json`, `artifacts.json`, then each run's raw evidence and `verdict.json`. An [operation over budget](contracts/verification.md#operation-budgets) or a lost target returns a nonzero status. The report lists every slower median as well. An incomplete series has no verdict. Keep it for diagnosis. To apply the current budgets to a completed series without changing its raw evidence or earlier verdict, run the following command with the directory containing its original report.

```bash
python3 tests/shared_diagrams/check-diagrams.py assess --samples "$MEASUREMENTS" --out "$(mktemp -d)"
```

## 3. Install the examples by hand

These two examples are temporary. [Transfer their checks to real consumers](contracts/fixtures.md) before retirement. Use a fresh disposable local demo with its own database, ports and state. Check that the standard local targets are unused before starting it. Preserve any existing demo.

```bash
bash scripts/core-stand.sh up
```

In another terminal run `(cd packages/maxitor/maxitor-core/web && npm ci --ignore-scripts)` if you run the browser checks from a separate checkout. Set `MAXITOR_STAND_OUTBOX` to the running stand's absolute `.core-stand/outbox` path and use its actual loopback port. Keep local mail enabled.

Open [local Maxitor](http://localhost:3000) in the demo organization as its administrator. Open Plugins and the marketplace. Confirm that Diagrams A and Diagrams B each have an install action and neither is enabled automatically. Install A alone, walk the five families, then install B and repeat. On another fresh local demo instance start with B alone. Inspect the production-profile catalog offline. Neither diagram plugin should be listed.

Open the examples as an ordinary member. Use Now to choose either revision and compare them. Select `accepted_user` and click blank space. Expect one selection and one clear. Both plugins show the same data and standard tools. No additional viewer service, package installation or session is needed.

Use the Maxitor navigation tree in each plugin. Under **Domains → OrganizationDomain**, open the entity, use case, event and two lifecycle views. Under **Applications**, switch between the cross-domain views. The active tree item follows links from hover cards. Check that each view has a single bottom toolbar with zoom, fit and the controls for that drawing.

In the application-wide use case view, choose **Collapse all boundaries**. Click the colored **OrganizationDomain** box. Its actions should appear while the other six domains stay folded. Click its heading to fold it again. With the box focused, press Enter to open it and Space on the heading to close it. Dragging a box should pan the canvas without opening it. **Expand all boundaries** restores the full view. Check the Actions and Roles icons under **Elements**.

In the map, scroll through all 20 node types. Search for **Action**, then clear the search. Check both logical and physical ERDs, the controls with **Boundary** turned off in use cases and the **1-hop** switch in single-domain views where supported.

## 4. Check Follow and isolation

The local Follow check moves the pointer across the same lifecycle state in two viewports, then pans the diagram. Compare the displayed marker with the matching source input relative to the state. Compare camera positions from each canvas origin in CSS pixels. The log reports how many positions the observer saw, the corresponding delays and the largest spatial errors. The sender can combine successive positions. Equal final coordinates alone do not prove continuous motion.

Open three independent browser profiles in the same organization. Anna leads on desktop, Boris follows on a phone-sized screen and Vera stays independent. Follow the [panel exercise](contracts/panel.md). Verify the three invitation connections separately. Change filters, reveal the other pane, try temporary exploration, return and change the active tab. Reconnect within the normal Follow window and check that the correct view returns. Stop Follow and check independent use.

```bash
export MAXITOR_STAND_URL=http://localhost:3000
python3 tests/shared_diagrams/check-diagrams.py plugins
python3 tests/shared_diagrams/check-diagrams.py follow
python3 tests/shared_diagrams/check-diagrams.py isolation --cycles 20
```

The commands use Chromium, local email confirmations and temporary browser sessions. Each command creates its own test accounts and installs the examples through the marketplace in disposable organizations. Run them against a loopback stand with the local mail outbox. To reuse the same three readers across all commands, set `DEMO_PRIVATE` to a fresh private temporary directory before the first run. It holds live session cookies. Remove that directory after the run and keep it out of the evidence.

See the [phase 3 results](plugin-check.md) for the tested artifacts, role checks and recovery cases. Use separate disposable test contexts for restricted access, delayed responses, invalid input and fault injection. Do not change the demo's membership policy. For Follow, check that a denied page leaves Boris on his last permitted page. On an accessible page, a denied record hides its card and pointer while Follow continues. Verify zero viewer requests, no restricted data after access loss and a successful retry in the same region. The unaffected region retains its focus, position and selection.

## 5. Compare the library versions in the two examples

From the repository root, use the prerequisites from step 1 with Docker running. The comparison uses the normal frontend builder and Chromium. It creates temporary directories outside the checkout. It needs no running Maxitor stand, database or marketplace installation.

```bash
.venv/bin/python -m pytest -q tests/packaging/test_diagram_releases.py tests/shared_diagrams/test_library_versions.py
export VERSION_EVIDENCE="$(mktemp -d)"
.venv/bin/python tests/shared_diagrams/check-diagrams.py library-versions --out "$VERSION_EVIDENCE"
```

By default the command builds both wheels. To use the [reviewed pair](plugin-check.md), append `--wheels /path/to/wheels` with one wheel per example. The command checks both checksums before use. Each run requires an empty evidence directory. The local R2 build adds an attribute to ERD links so the browser can verify that the new drawing code ran.

| Build step | Library loaded in A | Library loaded in B |
| --- | --- | --- |
| Build both examples with R1 | R1 | R1 |
| Change A's library pin and rebuild A | R2 | R1 |
| Restore A's original pin and rebuild A | R1 | R1 |

Expect `Verified R1/R1, R2/R1 and R1/R1` followed by the evidence path. Check `comparison.json` and the twelve ERD screenshots against the [phase 4 results](delivery.md). Image digests are compared within a run for each graph revision. The [build comparison](contracts/delivery.md#independent-library-builds) requires one build of B and rejects a changed drawing asset before bundling.

## 6. Verify the published guide and examples

Follow [the setup guide](../../packages/gnomon-graph-viewer/docs/setup.md) from the repository root. After the Python setup in step 1, the following commands need the neighboring panel and tokens packages and the two checked-in graph snapshots. The stand can be stopped for this step.

```bash
(cd packages/gnomon-graph-viewer && npm ci --ignore-scripts)
.venv/bin/python tests/shared_diagrams/check-diagrams.py guide
```

Expect `Guide verified`. The check covers the three public entries, operation results, setting defaults, local links and the invitation walkthrough. It verifies the npm archive in a temporary directory, type-checks the examples and runs them plus the lifecycle and region tests against the packed sources. Compare the six outcomes with the [expected results](../../packages/gnomon-graph-viewer/docs/setup.md#expected-results). The installed browser journeys in steps 3–4 exercise the actual Maxitor shell.
