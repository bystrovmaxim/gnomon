# Implementation plan · Maxitor design system

**Branch** `feature/issue-123-maxitor-design-system` · **Date** 2026-12-29 · **Baseline** `60ccff39`

**Input** [Specification](spec.md) · [Five clarified decisions](spec.md#clarifications) · [Issue #123](https://github.com/bystrovmaxim/gnomon/issues/123) · Step 16 of [#72](https://github.com/bystrovmaxim/gnomon/issues/72)

## Summary

Publish one interactive catalog at `/design-system` using the production controls and styles. A visitor opens it from the documentation. A signed-in user can also choose **Design system** from the avatar menu on desktop and phone. Both paths use the same demonstration data. Authors can try a control, locate its source, understand its placement and reuse it.

Start with an inventory and a running comparison. Have the maintainer review the catalog design before implementation and accept the running result. Correct confirmed discrepancies at their source. Make reuse part of the project workflow through a general constitutional rule, practical guidance, author and reviewer skills and checks that also run on direct edits.

## Technical context

| Area | Decision |
| --- | --- |
| Product and platform | Existing Maxitor core web application, desktop and phone browsers, local checkout and test stand. One public document and isolated example documents. No new service, marketplace plugin or production deployment. |
| Languages and dependencies | Node 22, TypeScript 5.9, Next.js 16.4, React 19, production CSS, `@maxitor/tokens` 0.6.0, `@maxitor/panel` 0.20.0 and `gnomon-graph-viewer` 1.0.7 at baseline. Keep Next's local package setup and the viewer's reviewed release contract. |
| Storage and data | Repository definitions, small synthetic fixtures and per-preview memory. No durable user state or new database objects. Python 3.12+, uv, the pinned AOA checkout, Docker and an isolated PostgreSQL 16 stand are used for production comparisons. |
| Checks | Node tests, TypeScript and production build, existing token and asset checks, renderer pin, pytest for runner wiring, Playwright and a manual comparison at matched sizes. Use negative controls to demonstrate the checks catch specific faults. |
| Performance | Load diagram dependencies and data on demand. Verify under `next start` with an isolated core API and a disposable account that unrelated workspace and sign-in visits and the catalog index do not download diagram workers or fixtures. Confirm no live application requests from examples and no retained workers, listeners or timers after leaving one. Preserve existing viewer checks. |
| Scope | Four stories, 14 requirements and six measured outcomes. Six catalog groups, five diagram families, both sizes, the complete #121 walkthrough and guidance for four subsequent plugins. Preserve existing plugin contracts, drawing algorithms, authentication and organization boundaries. |

## Constitution check

**Before research — pass.** The [constitution](../../.specify/memory/constitution.md) is at 1.13.0. The clarified specification and [checklist](checklists/requirements.md) identify the product rules, measurable outcomes and decisions that require the maintainer. The [repository rules](../../AGENTS.md) apply throughout.

| Rules | Design consequence | Evidence required during implementation |
| --- | --- | --- |
| I, II and workflow | One production name and owner per entry. Plan before tasks and analyze before implementation. | Reconcile producer inventory and catalog. Close critical analysis findings before code. Keep one authorized commit per issue phase and tick that phase after its commit. |
| III, 1–40 and 50–54 | Catalog metadata is a build input. No schema, domain model, resource, storage or migration work. | No database dependency for a public visit or offline review check. Use the existing isolated stand for comparisons. |
| IV and V | Separate proposals, explicit design decisions and measured results. | State and size coverage, matched production comparisons, controlled failures and recoveries. A successful check cannot approve a design. |
| 41–49 and 55–66 | Examples perform no business operation. Maintain existing session, gateway, role and panel protocol checks on live surfaces. | Direct and signed-in isolation tests, unchanged protected routes, no new action, transport, permission or secret. |
| 67–71 | No graph-producing model changes are planned. Follow the normal version, graph and PR rules. | Check graph freshness. If an affected graph input changes, generate it only with `./update-graphs.sh` after green phase tests. Check the pushed commit and require a current green PR before an authorized merge. |
| Governance | Add a general rule for reuse, admission before use and review evidence. | Obtain the maintainer's explicit instruction in the amendment turn. Use `/speckit-constitution` and a minor bump for a new section, expected 1.14.0 on this baseline. Keep concrete names, placement and examples in the guide. |

## Design decisions

**Implementation review on 2026-12-30.** Rule 72 of [constitution 1.14.0](../../.specify/memory/constitution.md#shared-user-interface-components) now governs reuse, admission and separate screen decisions. The guide, project skills and conditional template sections use the same sequence. The earlier checks describe the original 1.13.0 baseline.

- The [research](research.md) identifies the session, storage, rendering and CI boundaries. The [catalog contract](contracts/catalog.md) defines access and behavior without approving a layout.
- Reuse shared frame presentation with synthetic callbacks, production timeline fixtures and the existing panel host. Check the catalog and its listed example routes before renewal for document and client navigation reads, including filter and time changes in frames. Keep unknown example IDs local with a 404 and preserve gateway rules. Keep the existing administrator's test panel separate. Check the signed-in path before an organization is selected.
- Use `DiagramPanel` for plugin views and public `Diagram` for distinct standalone controls. Share the reviewed renderer pin, local fixture reader and entry IDs. Exercise the viewer’s filter explanation and reveal action without adding it to the plugin. Verify clean installs, copied packages, the stand and reduced builds. Register shared controls once across map, ERD, use cases, lifecycles and events.
- Use [catalog entries, scenarios and scoped decisions](data-model.md). Existing elements form the initial inventory. A new component or variant requires separate approval, catalog inclusion, usage documentation and passing tests before a consuming mockup uses it on the same branch. During initial setup mount the registered production example in isolation, then reuse the binding in the catalog. The maintainer reviews the screen separately.
- Apply the [review contract](contracts/review.md) independently of the contributor's tools. A reviewer's checkout must show the exact design covered, uncovered states and measured results. Scope each decision to its state and viewport. Track the tested implementation, binding, fixtures and tests separately from the design.

## Project structure

### Design artifacts

| File | Purpose |
| --- | --- |
| [spec.md](spec.md) and [checklist](checklists/requirements.md) | Agreed scope and readiness |
| [research.md](research.md) | Phase 0 findings, decisions and alternatives |
| [data-model.md](data-model.md) | Phase 1 records, ownership, relationships and transitions |
| [contracts/catalog.md](contracts/catalog.md) | Entry points, data boundary, production examples and placement |
| [contracts/review.md](contracts/review.md) | Skills, design admission, revision checks and PR behavior |
| [quickstart.md](quickstart.md) | Reproducible validation and expected observations |

`tasks.md` belongs to `/speckit-tasks`. The inventory, interactive `mockup/`, `design.json`, decisions and `verification.md` are implementation evidence.

### Source code and guidance

Paths below identify the planned change surface. Modify shared producers only where reuse or a confirmed discrepancy requires it.

```text
packages/maxitor/maxitor-core/web/
  app/(catalog)/design-system/             public index and entry links
  app/(examples)/design-system/examples/   isolated PanelDocument routes
  components/design-system/                catalog index, bindings and synthetic examples
  components/frame/ and components/scale/  avatar entry and reusable presentation
  proxy.ts, next.config.ts, renderer.lock.json, package.json and npm lock
  tests/ and scripts/                      proxy, build, token and stand exercises
packages/maxitor-panel/ and packages/maxitor-tokens/
packages/gnomon-graph-viewer/ and packages/maxitor/maxitor-web/client/
packages/maxitor-plugin-template/web/      Notes comparison
specs/084-notes-draft-published/mockup/    historical scenarios to verify
docs/design-system/                         index, six group pages and review procedure
.claude/skills/, .cursor/skills/, .dsh/skills/
AGENTS.md, .cursor/rules/ and .specify/templates/overrides/
.specify/memory/constitution.md             authorized amendment only
scripts/ and tests/scripts/                shared checks and stand preparation
.github/workflows/ci.yml                    unconditional design check
```

## Implementation sequence

Keep the five numbered phases of #123. The research and design stages of this planning command do not count as completed issue phases.

| Phase | Deliverable and exit condition | Traceability |
| --- | --- | --- |
| 1. Inventory | Map every production element, variant, source, consumer and placement. Inspect current behavior and record findings in #123 before changing it. Establish the baseline for the six groups and all five diagram families. | US1, US2 · FR-001, FR-003, FR-004 · SC-001 |
| 2. Live catalog | Present interactive desktop and phone mockups, including both entry paths, for approval. Build the approved catalog from production sources. Demonstrate isolation, complete coverage and matching Notes controls. Obtain separate acceptance on both sizes. | US1, US2 · FR-002–FR-005 · SC-001, SC-002 |
| 3. Reconcile differences | Prepare independent Notes histories before comparison. Check each applicable state and size for all #121 screens and nested surfaces. Verify installed Notes and panel builds after corrections. Test icon generation, missing signs, moving backgrounds, positions and style boundaries. Fix confirmed discrepancies once, add regressions and verify consumers. Return affected design changes for approval. | US2 · FR-005–FR-007, FR-012 · SC-002, SC-003 |
| 4. Rules and skills | Publish the guide, agree and apply the authorized amendment, integrate both skills and align the manual workflow. Include reuse, a missing behavior and a rejected substitute. | US3, US4 · FR-008–FR-012, FR-014 · SC-004–SC-006 |
| 5. Enforcement and release | Verify discovery independently for design, implementation and review in clean sessions. Prove the same checks locally and on PRs, including text-only changes. Exercise admission, first use, reuse and rejection. Complete the [verification guide](quickstart.md), version and release work. | US1–US4 · FR-005, FR-009–FR-014 · SC-001–SC-006 |

## Documentation and release

- Link the six group pages and the author and reviewer procedure from the [documentation index](../../docs/README.md) and [plugin tutorial](../../docs/plugins/tutorial/index.md). Add the catalog reuse exercise to [chapter 8](../../docs/plugins/tutorial/08-the-page.md) and its checks to [chapter 13](../../docs/plugins/tutorial/13-tests.md).
- Review the [Core API](../../docs/plugins/core-api.md), [responsibilities](../../docs/plugins/responsibilities.md), [concept](../../docs/plugins/concept.md), [core README](../../packages/maxitor/maxitor-core/README.md), [stand instructions](../../docs/how-to/run-the-core-locally.md) and affected package guides. Keep both API and responsibility links in the tutorial. Document any changed public component contract with supported use, errors, compatibility and a verified example.
- Document the [review exercise](contracts/review.md#future-plugin-reviews) for Backbone #144, Landscape #22, Container Graphs #77 and Graph Preview #148. Keep these plugins as future work.
- Raise all changed versioned levels, including Maxitor 4.28.0 and core web 1.26.0 from this baseline. Align package metadata and locks. Check packages touched by shared fixes and update renderer releases, affected consumer pins and release fixtures when needed. Preserve older published identities.
- Run the phase checks once with targeted negative controls. Resolve outstanding findings before the final documentation pass, then write the required dated package entries and one article in [the project changelog](../../docs/CHANGELOG.md) last. Keep the PR complete before opening. The closing automated run belongs to CI.
- With explicit authorization, start local browser checks immediately after each push, open the PR assigned to `bystrovmaxim` with `Closes #123` and enable automatic CI fixing. Verify the last commit's checks, browser evidence and merge state. Record the SHA and post-push results in the PR and leave the checked tree clean. Publication and merge require separate instructions.

**After design — pass.** The chosen interfaces preserve the existing public and authenticated boundaries, require no new data layer and separate recorded approval from test evidence. All requirements have an implementation phase and verification path. No constitutional exception is needed. The catalog layout, additions, running acceptance and amendment wording remain subject to the maintainer's decisions.
