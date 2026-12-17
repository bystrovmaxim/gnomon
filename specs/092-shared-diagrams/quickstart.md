# Validation walkthrough · Shared diagrams

[Plan](plan.md) · [Expected evidence](contracts/verification.md)

This guide defines the acceptance run for implementation. The current repository commands below can prepare the reference. The example listings and `check-diagrams.py` test commands are planned outputs. The steps below are acceptance checks, with the full timing comparison reserved for phase 5.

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

Expect hashes beginning `ffea872f` and `cffe7191` respectively. Require the full digests in the manifest. From the feature checkout use the planned test runner with the untouched reference source. It owns the temporary port, viewer server and production preview it starts. Freeze the conditions and statistic for each operation before capture.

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

## 3. Install the examples by hand

Use a fresh disposable local demo with its own database, ports and state. Check that the standard local targets are unused before starting it. Preserve any existing demo.

```bash
bash scripts/core-stand.sh up
```

Open [local Maxitor](http://localhost:3000) in the demo organization as its administrator. Open Plugins and the marketplace. Confirm that Diagrams A and Diagrams B each have an install action and neither is enabled automatically. Install A alone, walk the five families, then install B and repeat. On another fresh local demo instance start with B alone. Inspect the production-profile catalog offline. Neither diagram plugin should be listed.

Open the examples as an ordinary member. Use Now to choose either revision and compare them. Select `accepted_user` and click blank space. Expect one selection and one clear. Both plugins show the same data and standard tools. No additional viewer service, package installation or session is needed.

## 4. Check Follow and isolation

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

Use the distributed example sources, their locks, the approved R1 and R2 drawing library inputs, fixture data and the test entry point in a clean directory outside the checkout. The following planned check uses the normal frontend build. It leaves the demo untouched.

```bash
python3 check-diagrams.py library-versions
python3 check-diagrams.py guide
```

| Build step | Library loaded in A | Library loaded in B |
| --- | --- | --- |
| Build both examples with R1 | R1 | R1 |
| Change A's library pin and rebuild A | R2 | R1 |
| Restore A's original pin and rebuild A | R1 | R1 |

Follow the [build comparison](contracts/delivery.md#independent-library-builds). Verify the library digest loaded by each page and the drawings for both graph revisions. B uses the same output throughout. The integrity check rejects a changed drawing asset before bundling.

Run the documented examples and compare their output with the guide. Require complete public API coverage and zero broken internal links.
