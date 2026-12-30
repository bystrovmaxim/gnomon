# Research · Maxitor design system

[Plan](plan.md) · [Requirements](spec.md#functional-requirements) · Baseline `60ccff39`

These decisions resolve the implementation questions in #123. The observations below come from the checkout. The running comparison and the maintainer's design decisions belong to the implementation phases.

## 1. Where can a visitor try the same controls as a member?

**Decision.** Serve `/design-system` from a sibling root layout in the core web application. Use one plain link in the real avatar menu and link the guide to that document. Use fragment identifiers for entries. Keep the existing administrator's panel test where it is.

**Evidence.** [TopRow](../../packages/maxitor/maxitor-core/web/components/frame/TopRow.tsx) renders the shared account menu. Its organization actions have different permissions. The [core layout](../../packages/maxitor/maxitor-core/web/app/%28core%29/layout.tsx) loads sign-in styles and consent state. Even without that layout, the [proxy](../../packages/maxitor/maxitor-core/web/proxy.ts) normally calls `keepSession` and may renew or clear a cookie. A browser request log cannot see that server-side call.

**Alternatives.** A settings page excludes members and visitors. A second documentation site requires another build and risks showing a different release. Skip renewal only for the public catalog documents defined in the [UI contract](contracts/catalog.md). The [panel](../../packages/maxitor-panel/src/PanelProvider.tsx) calls `router.replace` for filter and time navigation. Test document and client navigation reads against the proxy with a session eligible for renewal.

## 2. How can a public example remain interactive?

**Decision.** Supply synthetic data and local callbacks at the existing component boundaries. Extract shared presentation from live containers only where necessary. Use the existing [timeline fixtures](../../packages/maxitor/maxitor-core/web/components/scale/fixtures.ts). For viewport-sized pages, use a same-origin example document with the production [PanelDocument](../../packages/maxitor-panel/src/PanelDocument.tsx) and [PanelPage](../../packages/maxitor-panel/src/PanelPage.tsx). Reuse [SidePanels](../../packages/maxitor/maxitor-core/web/components/frame/SidePanels.tsx) and [PageFrame](../../packages/maxitor/maxitor-core/web/components/frame/PageFrame.tsx) for comparison, with a local navigation target and no live authority.

**Evidence.** The panel depends on its provider, routing and full-viewport CSS. The real tree can fetch lists. Header actions can sign out or follow a member. The panel host can navigate to a workspace. [Scale](../../packages/maxitor/maxitor-core/web/components/scale/Scale.tsx), [personal cards](../../packages/maxitor-panel/src/content/AnchoredCards.tsx) and [diagram card fields](../../packages/gnomon-graph-viewer/src/lib/cardFieldsOpen.ts) use browser preferences. Same-origin frames share storage.

**Alternatives.** Screenshots omit interaction. Copying markup produces a second implementation. Mounting a live workspace with intercepted HTTP leaves navigation, storage and subscriptions active. Keep state in each example, provide a memory-backed preference adapter where necessary and retain the current defaults in production.

## 3. Which package supplies the diagrams?

**Decision.** Make core web a consumer of the [released renderer](../../packages/gnomon-graph-viewer/docs/setup.md) via the sibling file dependency, its own reviewed `renderer.lock.json` and the public [panel](../../packages/gnomon-graph-viewer/src/panel/index.ts) and [viewer](../../packages/gnomon-graph-viewer/src/index.ts) exports. The [standalone filter](../../packages/gnomon-graph-viewer/src/components/ui/ErdFilterPanel/HiddenMark.tsx) lets the user reveal a hidden row. The [panel adapter](../../packages/gnomon-graph-viewer/src/panel/tools.tsx) forwards only the label, absence and icon for a regular row. Exercise this difference with `Diagram` and `DiagramPanel` on the same fixtures. Lazy-load the selected family client-side. Use a workspace per region as in [Diagrams A](../../packages/maxitor-plugin-diagram-a/web/TwoRegions.tsx). One registration for a shared control can point to several family examples.

**Evidence.** The existing viewer and both installed examples have separate pins. The renderer ships TypeScript, CSS, worker and layout dependencies. Core web [transpiles sibling packages](../../packages/maxitor/maxitor-core/web/next.config.ts) and copies local dependencies during installation. Its [stand](../../scripts/core-stand.sh) can reuse an existing install and the [pointer benchmark](../../packages/maxitor/maxitor-core/web/scripts/run-pointer-benchmark.sh) stages a reduced checkout. Both must see the same renderer as the build.

**Build consequence.** Verify the checkout using `release.mjs --check` against the external pin. Check the installed runtime files against that manifest too. npm omits the development lockfile in a packed copy. Keep one React and panel instance, check module and worker resolution under the real Next build, refresh stale installs and include the sibling in reduced builds. Reuse the [fixture manifest](../../tests/shared_diagrams/resources/manifest.json) and typed reads to prepare a small reviewed, synthetic data set in core web. Validate its derivation in the repository. No build-time dependency on a running viewer, installed plugin or private graph.

**Alternatives.** Embedding a marketplace installation would require membership. Copying the renderer loses release verification. Importing the complete viewer would bring its router, room and history bindings. If a fix changes renderer bytes, follow the existing release process and check every affected consumer and the independent release exercise.

## 4. Which reported differences are still real?

**Decision.** Inventory first. Reproduce each candidate on the baseline and compare it at matching sizes and data before assigning a fix. The [stand publisher](../../scripts/core_stand_events.py) skips a known Notes package with the same version. Use a fresh installation and verify the actual built assets after a source or panel correction.

| Evidence in source | What needs a running comparison |
| --- | --- |
| The [Notes mockup](../084-notes-draft-published/mockup/index.html) lists 36 named screens. Its Draft comparisons 4.10–4.12 show actions alongside a stepper. The panel suppresses actions during comparison. | Inspect the actual pages, dialogs and embedded frames. Determine which actions survive each mode and whether the stepper takes their place. |
| The mockup's Published filter and the [running page source](../../packages/maxitor-plugin-template/web/app/%5Borg%5D/items/%5Bitem_id%5D/published/PublishedView.tsx) expose different choices. | Test authors, dates, change signs for missing categories and reset. Verify the same behavior on a phone. |
| The panel, canvas and drawing surfaces include background rules. A host may supply only a fallback. | Measure the visible field during pan and zoom, including two regions and a page without a canvas. Counting CSS gradients alone cannot identify a defect. |
| Shared classes span sign-in, frame, scale, panel and drawings. | Check computed styles, clipping and stacking in isolation and in the host, including opening and dismissing overlays. |

**Alternatives.** Treating every historical report as a defect risks changing correct behavior. A static script alone misses occlusion and keyboard reachability. At planning time both icon synchronization commands passed in check mode and the viewer pin matched release `1.0.7`. These results establish source agreement only.

## 5. How do later contributors find the same rules?

**Decision.** Put the procedure in `docs/design-system/`. Use two thin project skills, for authors and reviewers, in the three [installed integrations](../../.specify/integration.json). Route ordinary UI work through [AGENTS.md](../../AGENTS.md) and the [Cursor rule](../../.cursor/rules/spec-kit.mdc). Use project template overrides at the [existing resolution point](../../.specify/scripts/bash/common.sh) for screen scope, planning and task evidence. Keep system-specific examples out of the constitutional principle.

**Alternatives.** Editing three managed copies of each Spec Kit command makes upgrades fragile. A single named command misses routine design and review requests. A guide alone cannot enforce the rule when no agent runs.

## 6. How can checks recognize stale decisions?

**Decision.** Record the maintainer's decision in the feature specification. Derive a revision per subject, stage, state and size from only the inputs that affect that pair. An added phone scenario leaves the approved desktop design valid. Record the tested revision separately so an unchanged preview cannot hide stale test results. Compare against production declarations and changed paths independently of the records. The [review contract](contracts/review.md) defines the limits.

**Alternatives.** A commit hash changes when the decision itself is added. A checkbox survives a redesign. One hash for the whole repository invalidates unrelated approvals. A timestamp or successful test cannot establish who approved a design.

## 7. Where must enforcement run?

**Decision.** Provide a repository-only Node check, usable from a clean checkout, locally and in the unconditional Changes job. Call the existing [status disk](../../scripts/sync-status-disks.mjs) and [tree icon](../../scripts/sync-mockup-icons.mjs) check functions. Keep browser comparisons in the local stand workflow.

**Evidence.** [CI](../../.github/workflows/ci.yml) classifies changes confined to `specs/`, `docs/` and certain governance files as text. A mockup or approval could otherwise change without any heavy job running. [The runner](../../scripts/check_run.py) also distinguishes local browser work from CI. The current [browser sign-off](../../scripts/check_before_pr.sh) covers its selected rows only.

**Alternatives.** Requiring a live stand on every text change is unnecessary. A skill-only check leaves direct edits untested. Keep the static job independent of package installation and record the stand walkthrough explicitly alongside the existing pushed-commit evidence.
