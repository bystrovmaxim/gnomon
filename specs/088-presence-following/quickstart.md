# Validation guide for issue #76

The static prototype is available now. The live checks below are acceptance instructions for the implementation. A static walkthrough or a set of fake timers cannot establish that the gateway, a real plugin and two browsers agree.

With two followers who have different permissions, enter an admin-only section, then return to a page both can read. The restricted follower keeps their last authorized page and receives no protected address or overlays. Verify automatic resumption without rejoining, also in A/B. Revoke access to the retained page during the wait and verify the content clears.

## Prototype review (issue phase 1)

From the repository root:

```sh
python3 -m http.server 8876 --bind 127.0.0.1 --directory specs
```

Use the existing server if that port already serves this checkout. Open [administration](http://127.0.0.1:8876/072-maxitor-core/mockup/index.html?screen=76.1) and the [comparison canvas](http://127.0.0.1:8876/079-time-scale/mockup/index.html?screen=76.1#76.1). Use the [walkthrough](../072-maxitor-core/mockup/presence.md) for desktop and phone. In addition to the twelve existing states, bring the prototype into line with the clarified spec: independent presence with other people present, group-only cursors, resolving edits before Follow, follower controls, a disconnected leader, and capacity refusal. Record which states are simulated and the maintainer's outcome before starting production changes.

## Stand with real sessions

Use Docker, Node 22+ and the repository's uv environment. Run the [core stand](../../docs/how-to/run-the-core-locally.md) from the checkout under test:

```sh
./scripts/core-stand.sh up
```

Open the shell at http://localhost:3000. Create a test organization and disposable users with the approved invitation flow, deploy the tested Notes version and create a sample item. Use distinct browser profiles or Playwright contexts for different accounts and two tabs of one context for the multiple-tab case. Include a second organization with the same page path. For #76, verify collaboration end to end in the installed Notes plugin and core administration: tabs, write permissions, private group pointers, cards and return to the leader's camera, including A/B on supported pages. On the existing standalone ERD, check that ordinary pan, zoom and entity selection still work. Closing #76 does not require the graphs plugin. In #77 phase 5, install and enable the graphs plugin and open its ERD in two distinct signed-in browser sessions. Start following, point at a named entity and verify that both users see the pointer and permitted card on that same entity. Detach the follower's camera, press Return and verify that it matches the leader's frame while following continues. Record the browser result on #77; this check must pass before #77 closes.

| Walk | Expected evidence |
| --- | --- |
| Open independent tabs; focus the leader's Notes and Users tabs in turn. Follow from the header, navigate, change history and switch plugin. | One circle per person on the active page only. The following tab tracks the leader's active address. An independent tab retains its address and edit rights. |
| Start Follow while editing a note. Try Cancel, failed save, successful save and explicit discard on separate attempts. Repeat on a user form. | Draft survives cancel and failure. Following begins after successful save or explicit discard. The follower's direct mutation request is refused with zero data changes; the authorized independent tab can save. |
| Focus a follower’s second tab on the same page. Move over the same readable anchor in each tab and capture traffic at the follower and leader. | Boris follows Anna in tab F. He focuses his independent tab I on the same page and moves the pointer over a readable anchor. The header still shows Boris once. Anna receives zero pointer samples from I, and I receives zero peer pointers. Refocusing F and moving there restores ordinary group pointer delivery without a new Follow. |
| Build the two groups and independent observer from the spec. Move pointers at readable anchors, open a leader card, then split the chain. | Inspect received events as well as pixels: outsiders receive zero foreign pointers before and after the split; departed peers disappear immediately. No duplicate card and no stale pointer from a preceding group snapshot. |
| Pan away in A/B, inspect a tooltip, toggle each person's cards, return to the leader, then stop. Open People while editing independently and try Escape with a page popup open. Repeat on phone. | The same camera, selection, forms and toolbar still work. Exactly one return control; no change in header height. Four personal/leader card combinations. Existing dialogs keep keyboard and scroll behavior. |
| Switch the lead concurrently, attempt a cycle, interrupt the leader connection, and revoke access to a historical record and to an administration page. | One resulting leader and one authoritative group snapshot. Hand-over takes three seconds to become available again. A stationary pointer stays visible while its pane reports. A stale point expires after ten seconds. At 8 seconds following resumes read-only; at the 15-second deadline the follower stays independent. Revocation clears sensitive overlays and blocks content; no mutation or invitation is replayed. |

Use a deterministic clock for exact boundary conditions in phase tests. On the stand, record the observed state and elapsed time. Disable the connection through a fixture or controlled disconnect, leaving HTTP reads available when testing collaboration loss alone.

### Phase 2 verification, 12 December 2026

The development stand and a production Next build both returned HTTP 101 through their public origin and delivered the version 1 ready frame. A clean core-only installation also served the upgrade. On the development stand, Settings, Notes and a readable Notes item returned a roster. An unknown item returned an empty roster.

On an isolated PostgreSQL stand with four socket slots, Anna and Boris signed in through separate browser contexts. A 390 px viewport exposed both names in the header menu. Moving focus between Anna's Users and Plugins tabs changed Boris's roster. Navigating Anna's existing shell to the organization root kept its socket. A second organization on the same path showed its own people. With four sockets open, the fifth tab displayed the capacity notice and its ordinary organization request succeeded. Closing a tab admitted the waiting tab and cleared the notice. Closing the selected tab returned Anna's presence to her remaining tab. The deterministic core tests exercise the exact 15-second boundary, session expiry, stale socket generations and out-of-order page authorization.

### Phase 3 verification, 12 December 2026

To check the Notes tree, set `MAXITOR_STAND_URL`, `MAXITOR_STAND_CODE`, `MAXITOR_STAND_EMAIL` and `MAXITOR_STAND_PASSWORD` for a populated test organization. From the checkout run:

```sh
node packages/maxitor/maxitor-core/web/scripts/check-notes-draft.mjs --tree-only
node packages/maxitor/maxitor-core/web/scripts/check-notes-draft.mjs --tree-only --keyboard
node packages/maxitor/maxitor-core/web/scripts/check-notes-draft.mjs --tree-only --touch
```

Each run starts at the Notes root, expands the listed items in the sidebar, and checks the address and embedded canvas for Draft and Published. The mouse case holds the button down while presence can update. The touch case reopens the phone drawer for each selection. Run the script without flags to check saving a private draft and reading it after reload.

On a plugin page, open another person's card. A plugin that serves version 1 of its follow contract offers Follow. A legacy plugin such as Notes 0.15.0 shows the compatibility notice in the card. With Notes 0.16.0, start following on one item's Draft and open another item's Draft as the leader. The follower sees the second item, receives `403 following_read_only` on a protected write, and regains the editor after Stop.

Two Chromium profiles on an isolated PostgreSQL stand followed from the organization header. Switching the leader to Users left the ordinary member on the previous page with the unavailable notice. Returning to a readable Notes Published comparison opened both A and B at the leader's dates. Stop required confirmation and restored independent editing in place.

In Notes, Cancel and a failed save preserved the unsent text. A successful save or an explicit discard started following. A real gateway write and a direct Notes call with a pre-Follow bearer both returned `403 following_read_only`. Reading the persisted draft before and after showed no change. A separate binding in the same login added one note. Core tests also exercised a delegated token, stale revisions, chains, cycles, transfer and the 15-second reconnect boundary.

In a separate test organization, two administrators opened Users. Cancel preserved the invitation draft. Discard began following. A direct invitation from the following administrator returned 403 with unchanged invitation and outbox counts. Withdrawing that administrator's role removed the open Users page, retained the link and returned the viewer to the organization root. Following resumed when the leader returned there. Two followers with distinct grants received separate navigation decisions in the core tests. Allowing editor parameters into the shared query made the private-section regression fail in isolation. Restoring the filter brought the targeted checks back to green.

### Phase 4 camera checks, 12 December 2026

Set `MAXITOR_STAND_URL`, `MAXITOR_LEADER_EMAIL`, `MAXITOR_LEADER_PASSWORD`, `MAXITOR_FOLLOWER_EMAIL` and `MAXITOR_FOLLOWER_PASSWORD` for two accounts with access to the page. Set `MAXITOR_LEADER_NAME` to the displayed name (default Demo). Run the following against a populated stand from the checkout.

```sh
node packages/maxitor/maxitor-core/web/scripts/check-follow-camera.mjs
MAXITOR_CAMERA_PATH='/w/demo/core/settings/users?mode=side_by_side&from=2026-12-01T10%3A00%3A00.000000Z&at=2026-12-02T10%3A00%3A00.000000Z' node packages/maxitor/maxitor-core/web/scripts/check-follow-camera.mjs --phone
```

The original phase 4 check compared the centre and zoom. The current Users check compares the rendered table and its offsets from all three layer tabs at six window widths across both sessions. It also verifies all six columns move 400 CSS pixels with a horizontal pan and checks local tab centring after Stop. Set `MAXITOR_LEADER_BROWSER_PATH` to a Chromium-family executable to exercise two different browsers. Starting Follow preserved the leader’s unsent invitation, selection, focus and dialog scroll. Escape closed the viewer’s user card and kept following active. In the phone comparison, scrolling the filters kept the camera attached. Tapping Zoom detached it, the leader’s changed filter reached the viewer, and Return restored the latest camera. Desktop Notes Published also passed with separate cameras for A and B. Stop kept the last camera in place. In an isolated copy, accepting a zoom above 4 failed the camera protocol regression alone.

### Phase 5 card checks, 12 December 2026

Use the same browser account variables as for phase 4. On the QA stand, set `MAXITOR_CAMERA_PATH` to Users, Organization or a Notes 0.17.0 Published comparison with a visible revision. Run the existing browser entry point with `--cards`, then with `--cards --phone`. It checks the four combinations of the two toolbar switches at a common anchor. In A/B it also checks that selecting B leaves A clear. A fresh signed-in context on a 390 px viewport provides the touch input.

On a Notes Draft with a saved private note belonging only to the leader, run with `--cards --private-draft`. The receiving socket’s authorized map must be empty and its page must have no shared overlay. On a disposable Users fixture with two administrators, `--cards --revoke-test-admin` removes the follower’s role while the overlay is visible, waits for the unavailable notice and restores the role. The core regression repeats the access decision on historical A/B snapshots and an independent tab. Removing the record check in an isolated run failed that regression alone.

On the isolated stand, Chrome passed five browser runs with two sessions. Mobile Organization retained a tapped card after focus moved to the canvas. Desktop Users removed the overlay on role revocation. Desktop and touch Notes Published exercised the four switch combinations in B and opened a real change card with the stepper. The independent pane A stayed clear. The private Draft case delivered an empty card map. Notes 0.17.0 was installed in the test organization; the main demo kept 0.16.0.

### Phase 6 leadership checks, 12 December 2026

With the same two browser accounts, run the following command against Users or a populated Notes 0.18.0 Draft. Add `--phone` to open the following controls from the phone sheet. A side-by-side address checks that the two existing frame documents receive the same read-only revision.

```sh
node packages/maxitor/maxitor-core/web/scripts/check-follow-camera.mjs --take-lead
```

On the isolated stand, the first follower sent `take_lead` at revision 1 and received `ok` at revision 2. On desktop and a 390 px touch viewport the former leader recovered the exact unsent text after following to another page, stopping and returning to the original editor. The test checks both clients’ WebSocket traffic and HTTP request bodies for the private marker. Administration also passed a phone comparison with a single notice and the same mode revision in both panes. Use `--take-lead --legacy` on Notes 0.17.0 Draft to verify the capability boundary with a dirty editor.

The registry tests use a controlled clock and three people in a chain. They exercise the competing command, a replay after another transition, an independent tab and the exact cooldown deadline. Shortening the deadline to 2.999 seconds failed only the boundary test. QA used its own organization for Notes 0.18.0.

## Load and saturation

Drive one real core process through the public route. Isolate the generators from the measured browser and record commit, CPU/RAM, worker count, browser/device, message size, test duration and network. Start with an idle baseline. Run one group with 100 connections and 100 moving pointers, then 1,000 connections and 10 moving pointers. Each mover emits 20 updates/s on readable anchors. For each workload, warm up for 30 seconds, then measure for 2 minutes. Exclude warm-up samples. Pass when p95 movement-to-display latency is at most 200 ms, p95 observer frame interval is at most 33 ms, there are zero unexpected disconnects, and the pending delivery queue shows no sustained growth at constant offered load. The two timed runs take five minutes in total, excluding setup. Record offered, accepted and displayed updates separately: combining positions into one frame changes message counts. Capture end-to-end movement-to-paint latency (synchronized clocks or one instrumented clock), frame-time percentiles and unexpected disconnects. Also observe queue growth, dropped superseded positions, CPU, memory and outbound bytes. Check an independent tab receives zero pointer traffic throughout.

Measure sustainable simultaneous connections independently of group size. Increase connections in steps under a stated workload, identify the last stable step and report the limiting resource. When establishing the per-process capacity, confirm the candidate sustainable connection count with a separate 10-minute hold at constant load. Report queue depth over time and disconnects; a growing backlog or unexpected disconnect invalidates the candidate. Record the queue depth throughout each hold, not just the final sample. If a candidate fails, test a lower count. At the configured admission limit, open an extra tab, perform an ordinary authorized page action, observe the header notice and keep an existing group moving. Release one slot: the waiting tab should resume presence and clear the notice automatically. Keep measured capacity, hardware and observed latency together in the result. Neither target workload is a published capacity guarantee.

For each implementation phase run its targeted tests and make the new regression fail in isolation before restoring the fix. Record browser evidence against the pushed commit and run the closing suite in CI as prescribed by the repository.

### Phase 7 pointer checks

Run the group and tab privacy cases with the real WebSocket adapter. The tests include all seven signed-in people, a historical record, a paused writer during a split, independent tabs in both directions, expiry and grant revocation.

```sh
uv run --all-extras --all-packages pytest -q packages/maxitor/maxitor-core/tests/test_presence_relay.py
node --test packages/maxitor-panel/tests/anchors.test.ts packages/maxitor/maxitor-core/web/tests/presence-tabs.test.ts
```

Use the same two authorized browser accounts and environment as the camera checks above. Set `MAXITOR_CAMERA_PATH` to a populated Notes Published or administration comparison. Both instants should have at least one readable record. The probe measures the recipient’s dot in the coordinate system of each pane.

```sh
node packages/maxitor/maxitor-core/web/scripts/check-follow-camera.mjs --pointers
node packages/maxitor/maxitor-core/web/scripts/check-follow-camera.mjs --pointers --phone
```

The load fixture has its own PostgreSQL database on port 55777, one instrumented core on 8077 and a production Next frontend on 3077. From the repository root, run the launcher in a terminal. It keeps its database, generated sign-ins and local builds in a dedicated container and under `.core-stand/phase7`.

```sh
packages/maxitor/maxitor-core/web/scripts/run-pointer-benchmark.sh
```

With the stand answering, run the two workloads sequentially from the repository root. Install the pinned Playwright Chromium build for the observer first. Each full roster is formed through authenticated Follow commands. During measurement, the simulated tabs consume real frames and a browser measures the actual cursor overlay. The ten-minute hold starts a separate measurement window after the two-minute result.

```sh
export MAXITOR_LOAD_ACCOUNTS="$PWD/.core-stand/phase7/accounts.json"
export MAXITOR_QUEUE_LOG="$PWD/.core-stand/phase7/queues.jsonl"
web="$PWD/.core-stand/phase7/packages/maxitor/maxitor-core/web"
"$web/node_modules/.bin/playwright" install chromium
node "$web/scripts/check-pointer-load.mjs" 100 100 120 30
node "$web/scripts/check-pointer-load.mjs" 1000 10 120 30 --hold --saturation
```

The JSON output carries the measurement boundaries, browser, offered movements, accepted samples, coalesced positions, payload bytes, observer paints, process CPU and peak resident memory. The one-second queue series contains the Unix time, admitted sockets, pending senders, total queued events and maximum queue length on one socket. The server counters use the first and last telemetry samples inside the measurement window. Use `MAXITOR_CHROME_CHANNEL=chrome` to repeat with the installed Google Chrome. Record the empty-page frame interval in the same browser. [Phase 7 measurements](verification.md)

## Shared form checks

Run `check-follow-camera.mjs --forms` against an isolated Notes Draft and repeat with `--phone`. The two signed-in sessions exercise a new note, 10,000 Unicode characters, clearing, closing, a previously unknown HTML dialog and an invitation from the profile menu. The test decodes the sender's preview frames to check secret exclusion and watches the receiver for Notes writes. Use the same flag on Settings → Plugins to check the private release form and upload sheet. Use `--header` on Users for avatar placement and persistent notices.

Use `--forms --pixels` on a Notes Draft and on Settings → Plugins with two desktop sessions. The test compares each control rectangle and scroll position directly. It also compares every RGBA channel in a full dialog crop once per state. One changed pixel fails the check, including during typing. The browser hides the blinking caret and disables animations during capture. A solid backing under the scrim keeps unrelated private data out of the rounded corners. The pointer over an editor is checked separately after the image comparison. Use `--forms --phone` for a narrow recipient with clipping and exact control geometry.

For Settings → Plugins, run Chrome in both sessions, then set `MAXITOR_LEADER_BROWSER_PATH` to the Yandex Browser executable and keep Chrome as the viewer. The 13 comparisons include changing the leader's width and height by one CSS pixel, restoring the viewport and resizing the viewer. Each capture also checks the middle of the focused field's top border against its computed colour. Identical blur on both sides fails this check.

Repeat the desktop checks with `--forms --pixels --retina`. Both sessions use two device pixels per CSS pixel on each axis. The comparison reads the original device pixels at both scales. A 521 × 418 capture at 1× becomes 1042 × 836 at 2×.

On Users run `--pointers`. Cross the table padding, border, heading, row, name button, search, tab, Invite and its dialog. The marker must remain mounted and visible for the entire path and a 10.5 second pause. An out-of-view Invite button should produce a marker at the edge. Leave the pane and check immediate removal. Repeat on a comparison URL to check A/B isolation.

Run `node scripts/check-follow-camera.mjs --toolbar` from the core web directory with the same stand and accounts as the camera checks. Repeat with `--phone`, installed Notes and a side-by-side comparison. After a personal pan or zoom, compare the centre and size of Return with the buttons in each visible pane. At 390 and 955 CSS pixels the check also measures the painted zoom symbols at 2×. Return must stay clear of page actions such as Publish as the window resizes.

Run the camera check with `--reconnect` on Users. Drag the follower’s view and verify exactly one return button at the lower right. Move and zoom as the leader, then click the button. The follower should show the latest transform and receive subsequent movement. Repeat the camera check on both a Users and a Notes Published comparison URL. Change a filter while detached and verify both panes after return. Moving one side must leave the other untouched.

Run `node --test packages/maxitor-panel/tests/windows.test.ts` for structural, appearance, caption and page-scope checks. Run `python -m pytest packages/maxitor/maxitor-core/tests/test_follow.py` in the repository environment for socket validation, blocked delivery and the read-only boundary.

## Selection and navigation checks

On the isolated stand, use the two signed-in accounts and path variables from the camera checks. Run `node scripts/check-follow-camera.mjs --attention` from the core web directory. Choose Settings → Users for two administrators, then repeat with `--phone`. The desktop test first creates an actual Plugins → Users history entry. Try a tree link, Back, browser history, a link inside the iframe and a layer tab. The dialog names the leader, Keep leaves the address unchanged and Stop allows the link to open.

Repeat on a Notes item. With a published revision and a separate unsaved note, add `--private-draft`. The test checks the WebSocket in addition to the DOM. Revision zero is private. Open and close the time-scale legend, test native and ARIA disclosures, collapse and reopen the tree, and stop while the leading branch is closed. The follower's own branch returns. Repeat on side-by-side Users and Notes Published URLs. Selecting either pane must leave the other clear.

## Full document reload

Run `node scripts/check-follow-camera.mjs --reload` with the two authenticated test accounts and Settings → Users. The check refreshes the follower, then the leader, then both together. The viewer must keep its original binding and receive current camera movements without a second Follow command or a writable interval. Open another tab with an opener, refresh it and verify independent editing remains available. Switch to History, reload the follower, return to Users and verify continued movement. Stop, reload and check that Follow remains off.

Repeat with `--phone` on Users and with a Notes item on desktop. On side-by-side Users and Notes Published use `--reload --slow-first-pane`. The harness holds the first panel until Follow is pressed. The editor probe must wait for both listeners. Check both camera transforms after each reload.

## Check Follow controls and exit

Use two signed-in sessions on Users. Start following and click the leader’s name in the status. No confirmation should open. Stop and Take lead must line up with the time control. Resize to 390 and 320 CSS pixels. The compact Following menu offers both actions, and the time label, arrows and profile remain visible. Confirm Stop. The controls disappear without a completion message. A new follower’s existing notification remains independently dismissible.

Run `check-follow-camera.mjs --reload` on Users and an installed Notes item. Repeat `--reload --slow-first-pane` in a side-by-side view. The reloaded frame must wait for that document’s canvas before forwarding the first position. Compare the origin and zoom exactly in each pane.

## Check the local notification stack

Run the existing two-session `check-follow-camera.mjs` setup with `--header --reconnect` on Users. Leave the first notice open, stop, follow again and reload. Expect one card with the person’s initials, name, “started following you” and a close button. Dismiss it and follow again. One new card appears. Repeat `--header --phone` with an installed Notes panel. Its own “Draft saved” notice stays in the sending tab. Repeat the Users scenario with `--take-lead` for the separate handover caption.

From the repository root run `uv run --extra dev pytest -q tests/scripts/test_plugin_core_api.py tests/scripts/test_tutorial_quotes.py` to check the plugin documentation against the source.
