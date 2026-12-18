# Phase 4 · Independent drawing library versions

[Steps to reproduce](quickstart.md#5-compare-the-library-versions-in-the-two-examples) · [Build contract](contracts/delivery.md#independent-library-builds) · [Marketplace packages](plugin-check.md)

On 2026-12-17 we opened two graph revisions in both examples after each build step. All twelve Chromium pages loaded the intended library and drew the three invitation relationships. Diagrams B kept its original build through both changes in A.

| Step | Diagrams A | Diagrams B | ERD screenshots against the first A build |
| --- | --- | --- | --- |
| Build A and B | 1.0.7 · R1 | 1.0.7 · R1 | Both revisions matched in B |
| Rebuild A | 1.0.8 · R2 | 1.0.7 · R1 | Both revisions matched in A and B |
| Restore A and rebuild it | 1.0.7 · R1 | 1.0.7 · R1 | Both revisions matched in A and B |

## What changed in A

The [comparison](../../tests/shared_diagrams/releases.py) used the two reviewed 1.0.5 wheels from the [installed checks](plugin-check.md#native-diagram-controls). It verified their SHA-256 values before extraction. A fresh wheel build of each project reproduced those digests. Each isolated build used the core's standard frontend builder, locked dependencies, offline Next.js build and a standalone image on loopback.

Only A's `web/renderer.lock.json` and `web/vendor/gnomon-graph-viewer` changed. The test builds R2 from a copy of the verified R1 tree, with a patch version in the package and npm lock and one change to the ERD renderer. R2 records the target entity in the SVG attribute `data-erd-target`. The [browser check](../../tests/shared_diagrams/browser/versions.ts) read the release from each loaded page. Only the two R2 pages had the new attribute on all three links. The test restored the exact R1 files and pin before rebuilding A. R2 stays local to this comparison.

| Drawing library | Contract | SHA-256 read from every page with this version |
| --- | --- | --- |
| [R1 · 1.0.7](../../packages/maxitor/maxitor-web/client/renderer.lock.json) | 1 | `7414cc7039bfd36aaba7498a479b08c3ab4a01ee01309b8170f7c8ee84ded3a0` |
| [R2 · 1.0.8](../../tests/shared_diagrams/r2.lock.json) | 1 | `eb2bf5353347f4d8eca8922c2a8b7428ee12402249111522bde5df9d5e82db2e` |

B ran from the same container throughout. Its Next.js build ID was `N_zjNvwjCH_z3HeZxiwgy` and its image digest was `sha256:1538dab7c4af33ca2964c281b22dcccae9561cbaeb08dfeb1a442db16d1129d6`. The build sequence was A, B, A, A. Each run records its own image and build IDs in `comparison.json`.

## What the pages drew

The runner verified the two graph files from Git and the [private fixture](../../tests/shared_diagrams/resources/manifest.json) from each wheel. Playwright answered each page's single-revision reads from that wheel at the requested timestamp. It opened a new browser context for each page at 1440 × 900. The comparison required distinct anchors for `accepted_user`, `decided_by` and `invited_by` from `InvitationCoreEntity` to `UserCoreEntity`. Only the later revision included `EventInstallationCoreEntity`.

| Revision | Graph SHA-256 | ERD screenshot SHA-256, six matching images per revision |
| --- | --- | --- |
| Earlier | `ffea872f59a6898a77c981b78c996eed5eeb41d5f9694c4b793922ee51977689` | `76759378a79c07c6d967dc01812ad0ee53c185f04b12cec19c95410a254b867e` |
| Later | `cffe71915d9550c1d742349ae2ae95bd83f1ec5016de98c706357988a5aa5e77` | `cef064652ff200d26eb42feedd931cedfbb82f0a3efc8572ac000a769eb5f7ac` |

## Failure checks

Changing the ERD worker while keeping its approved pin failed integrity verification before bundling. Temporarily disabling the build sequence check caused only the extra B build test to fail, even though the simulated second build had identical bytes. After restoring the check, all 63 focused tests passed. The comparison never publishes an offer, changes a plugin installation or starts an event service.
