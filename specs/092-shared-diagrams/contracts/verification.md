# Contract · Evidence and release gates

[Plan](../plan.md) · [Specification](../spec.md) · [Run guide](../quickstart.md)

## Freeze the reference before moving code

Build the production viewer at `fa21a9d12b94da10728a43197df5d06fb941beff` from a clean source tree. Preserve its artifact digest and lock, the host and browser environment, the pinned pair and the exact stress inputs. Capture the inventory, raw timings, requests, reference screenshots, extracted semantic facts and existing failures before changing imports or drawing code. Keep a reviewed manifest and compact results in the feature folder, with immutable redacted evidence referenced by digest. Never refresh the reference from the candidate.

## Acceptance matrix

| Gate | Exercise | Required evidence |
| --- | --- | --- |
| SC-001 · Story 1 | Current viewer in Chromium, Firefox and WebKit. Wide and phone viewports, original sources and saved links. All five families, the ten ERD layout and grouping combinations, all existing entry points and supported One, Diff and split states. | Same visible objects, original fields, endpoints, frame and copy identities, positions, directions, labels, counts, signs, filtered steps, tools and detail origins. Same native data reads, lazy boundaries and restoration. Review every visual difference. |
| SC-002 · Story 3 | [Three-person Follow](panel.md) in both plugins for each family and both panes. Different screen sizes, active tabs, explore and return, reconnect, stop and revoke. | Correct object and pane each time. No extra connection, control, echo, repeat, write, disclosure or effect on the third reader. Read-only following tab and independent recovery. |
| SC-003 · Story 2 | Ten plugin and family combinations. Admin and ordinary member, both revisions and the known comparison. Automated one-revision, nonmember and former-member cases. | Same allowed tools and data as the viewer. For each of three distinct invitation relationships, exactly one selected and one cleared notice. Zero forbidden bytes and zero viewer-server requests for SC-002 and SC-003. |
| SC-004 · Story 4 | Twenty cycles with two live regions and overlapping identifiers. Hide, resize, reveal, focus, replace, revoke and dispose while work is pending. | Count viewers, outstanding work, listeners, observers, workers and retained graphics resources. Return to the initial active count each cycle. Zero late notices, wrong hits, interference or mutations. Every recoverable case works in place. |
| SC-005 · Story 5 | Manual demo installation in phase 3. In phase 4 run [independent library builds](delivery.md#independent-library-builds) with A on R1 → R2 → R1 and B on R1. | Verify the loaded library versions, digests and drawings on both graph revisions. B is built once and its output stays identical. Reject a modified library asset before bundling. |
| SC-006 · Story 1 | Production reference and candidate under the matched protocol below. | All medians stay within their [operation budgets](#operation-budgets), all previously reached targets hold, no incomplete large ERD and no concealed reference gap. |
| SC-007 · All stories | Clean installation and guide walkthrough with only distributed materials. | Match every public symbol, option, default, event, result and failure to documentation and an example or test. 100% coverage, zero broken local links and all expected outcomes. |

For screenshots pin browser build, device scale, viewport, fonts, locale, settings and input. Wait for fonts and the intended layout or map level. Compare within the same engine. Preserve screenshots and diffs with an explanation for each intentional difference, including any missing sign corrected under FR-003. Never mask a drawing, control or clipped region. Check exact semantic results independently of pixels.

Exercise the entire edge-case table in the specification. Include invalid IDs and endpoints, equal captions and a controlled rename, zero counts, empty filters, failed details, denied data, malicious text, unavailable drawing resources, stale completions and a modified library asset. Check the neighboring view and saved input hash before and after each fault.

## Matched measurement protocol

1. Reuse [the generator and probes](../../../packages/maxitor/maxitor-web/client/scripts) and the conditions from [the large map](../../040-full-graph-map/spec.md) and [large ERDs](../../071-erd-frames-folding/spec.md). Freeze a 30-copy map and one ERD targeting 1,000 tables. The 30 copies of 34 tables give 1,020 tables for every ERD measurement, including Follow. Record source hash, generation parameters, actual node, edge and table counts and artifact hashes. Use the same files on both sides. Whole copies can exceed the nominal table count.
2. Use the same computer, power profile, OS, pinned Chromium, GPU mode, display scale, 1600 × 900 viewport, running server build, graph cache, browser cache, fonts, layout, frames and scripted interactions. Separate cold and warm conditions. Pin observer viewport, machine and network conditions too. Keep unrelated load and dev instrumentation out of both builds.
3. Measure first useful picture, worst main-thread pause, pan and zoom frame intervals, filter response, detail opening, hover, repaint, fold, unfold and layout settling wherever supported. Include the [two Follow measurements](#follow-measurements) for existing shared interactions. Capture settings and input per sample. For the first picture use the browser timestamp at the first frame showing the expected content. A polling loop may wait for completion but its wake-up time cannot serve as the measurement. Keep overview bytes, progressive request sequence, first preparation and cached return separate.
4. Run five matched pairs per condition, alternating the starting build. Repeat the untouched build alongside the candidate even though initial reference measurements already exist. Retain raw values before any display rounding. A condition includes dataset, operation, layout, grouping, cache state, viewport and observer role. Freeze the operation list, units and per-run statistic for each condition before the first reference sample.
5. Sort the five elapsed values per build for each condition. Compare the third candidate value with the third reference value plus the [operation budget](#operation-budgets). Report all increases using the recorded precision. Keep every pair and assess each condition separately. Reject incomplete pairs, non-finite values, mismatched inputs and changed environments. Report an invalid run and its cause before rerunning an affected condition.
6. Retain previously achieved absolute targets as additional gates. For the map include the overview, byte, frame, filter, detail, pause and layout limits in the linked specification. For the default 1,000-table ERD include the first picture, pause, hover, paint, movement, fold, filter, settle and follower limits. Record other layouts and frames-off results. The ERD must finish, contain all 1,020 tables before filtering and respond to every operation. Publish old misses under [#87](https://github.com/bystrovmaxim/gnomon/issues/87) beside the new numbers. They still have to pass the paired rule.

Record the build IDs, condition key, pair index, execution order, raw samples, units, medians, prior target, result and evidence path. A faster render cannot compensate for slower navigation. If a gate fails, isolate the regression, correct it and keep the failed evidence. No implementation result is claimed by this plan.

### Operation budgets

On 2026-12-18 the maintainer approved the following additional time or size in #145 before the final five-pair verdict. The original capture, input digests, gesture sequence and measured values stay unchanged. The table applies separately to every layout, role, operation and dataset.

| Measurement | Maximum increase over the paired reference median |
| --- | --- |
| Mean frame interval during pan or zoom | 2 ms |
| Worst frame interval during pan or zoom, including Follow | 16.7 ms |
| Longest main-thread pause during preparation, opening or interaction | 16.7 ms |
| First visible response to motion, hover, filter, paint, fold or unfold, including Follow | 16.7 ms |
| Detail read | 16.7 ms |
| First picture with a warm cache or time for layout to settle | 100 ms |
| Cold preparation of the map | 3% of the reference, capped at 2,000 ms |
| Map overview bytes | 0 bytes |

Keep any absolute target met in the frozen capture or by the matched reference median. Existing gaps remain visible. A candidate within budget still fails if it loses a protected target. Missing evidence, an incomplete drawing or incorrect behavior always fails. Preserve the initial verdict when reassessing a recorded series.

### Follow measurements

Reuse [`followEveryDiagram`](../../../packages/maxitor/maxitor-web/client/scripts/check-layout-determinism.ts) in the current viewer. Keep its final camera and drawing checks. Use the same scripted actions before extraction and on both builds in the five matched pairs. Put both pages' browser timestamps on one monotonic clock.

- **Visible delay.** Measure from the leader's input to the first frame on the follower showing the corresponding change. Include the existing 1,000-table ERD fold, filter and paint cases.
- **Movement frame interval.** During continuous pan or zoom, record the intervals between successive frames showing movement on the follower. Use the longest interval per run for each gesture.

Compare the two medians independently under the rule above. Message arrival, polling, fixed waits and unchanged frames cannot stand in for a visible change. A missing matching frame or fewer than two movement frames for a continuous gesture makes the sample incomplete. Never record a missing measurement as zero.
