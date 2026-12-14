# Presence and following prototypes — issue #76

The maintainer accepted the desktop and phone demo on 12 December 2026 and authorized core implementation.

When the leader opens a section a follower cannot read, keep that follower on their last still-authorized page, keep the follow link and its read-only restriction, and show a generic unavailable-section notice. Withhold the protected address, records, cards and pointers. Clear content immediately if access to the retained page is revoked. As soon as the leader returns to a section the follower may read, automatically apply the leader's current authorized view, including the selected historical moment or A/B comparison. No new Follow action is needed. Evaluate this separately for each follower.

The existing core and time-scale prototypes now share `presence.js` and
`presence.css`. Their earlier screens remain in the same navigators. No
production package or transport is changed.

## Accepted requirement: collaboration wraps the existing page context

1. Presence and following are a wrapper around the already working page. The page keeps ownership of its content, panel address, filters, selected moment and comparison mode, canvas, camera, selection, cards and ordinary controls. This issue adds collaboration around that context; it does not replace the page with a collaboration-specific implementation.
2. The wrapper observes and applies shared state through the existing panel, canvas and anchor interfaces. The same page components and behavior serve independent viewing, leading and following. A missing integration hook is added at that boundary without changing the page's ordinary behavior.
3. Enabling presence, another person arriving, opening the participant panel or ending following must not reset the page context, refit the camera, rebuild the layout or change how existing controls work. Only the collaboration behavior explicitly specified in this issue may apply the leader's state to a follower. People outside that group keep their own context.
4. The existing shell and controls remain in place: participants and following use the existing top row without adding height or reducing the canvas; the cards switch stays in the bottom toolbar. Collaboration adds its own controls and overlays without reorganizing the working page.
5. Acceptance compares the same page and user actions before and after integration: independent use retains its existing behavior; following adds only the specified synchronization; loosening and returning the camera, ending following and disconnecting preserve the remaining page context and ordinary controls. Check this on the ERD, A/B comparisons and core administration, on desktop and phone.

Source: issue #76, section 1.9. This is a requirement of the feature, not a general repository editing rule.

## Open the prototypes

- [Administration](index.html?screen=76.1): Users and Organization in the existing core frame.
- [Canvas and comparison](../../079-time-scale/mockup/index.html?screen=76.1#76.1): the existing panel test with tables, anchors and A/B views.

Both links work from the filesystem and from a static HTTP server. Choose
**Presence and following · #76** in either navigator. Screens 76.10–76.12 use
the existing 375 × 812 phone frame; the others use the 1360 × 840 desktop frame.

## Walk the design

| Screen | What to try |
| --- | --- |
| 76.1 | Open People and follow Ilya or Olga. |
| 76.2 | Move the leader to another page with the fixture control below the device; stop following with the button or Escape. |
| 76.3 | Return to the leader's frame. On the canvas, pan or zoom to detach again without leaving the group. |
| 76.4 | Turn off your cards: your card disappears while the leader's remains. Toggle the leader's cards independently below the device. |
| 76.5 | Take the lead from a following chain. Simulate Olga taking it back; the button is disabled for three seconds. |
| 76.6 | Try following Olga, who follows you in this fixture. The cycle is refused and the current group stays. |
| 76.7 | Reconnect at 8 seconds to keep following, or advance to the 15-second deadline to end following. After expiry the returning leader appears in People. |
| 76.8 | Inspect the inaccessible page: no record, pointer or shared card remains visible. |
| 76.9 | Inspect the empty presence state. |
| 76.10 | Use the phone's loose-frame return control. |
| 76.11 | Open the phone's people sheet and change the group leader. |
| 76.12 | Inspect a shared card on the phone. |
| 76.13 | Seven people share the page. Three peer pointers are visible. When Olga stops following Ilya, only Olga’s pointer remains. Stop following to clear it. People still lists all seven. |
| 76.14 | Switch from your following tab to your independent tab on the same page. Move your pointer from each and compare the received sample count. Move the leader to another tab and compare the two page rosters. |
| 76.15 | Start following with a draft. Cancel, try saving an empty field, save a valid edit, or discard. Reopen the scenario to compare outcomes. |
| 76.16 | Save a draft during capacity refusal, then release a server slot. The roster returns automatically. |
| 76.17 | Change your draft as leader, simulate a hand-over to Olga and navigate. Stop following to resume editing the same draft. |

The controls **below** the device simulate another participant. They are not
proposed product controls. The product contains the participant circles,
follower counts, people panel, following status, Take the lead, Stop following,
Cards and tooltips, and the return-to-frame control.

Before this change, the time-scale prototype had two decorative participant
circles and the administration frame had an empty presence slot. Both now offer
the same interactive states. For example, opening 76.6 and pressing **Follow
Olga** produces “Cannot follow Olga: she follows you. Your current group is
unchanged.”

## Verification — 19 November 2026

Checked in the in-app browser against a static server rooted at the issue-76
worktree:

- All twelve scenarios opened in both prototypes (24 states).
- Desktop and phone screenshots were inspected; the existing time-scale
  screen 1.1 still opened without presence controls after leaving a #76 screen.
- Return to frame removed the loose-frame control; Take the lead changed the
  group state and showed the notice.
- A following cycle was refused; advancing a disconnected leader's grace
  period ended following.
- Turning off personal cards left the shared card visible.
- A simulated hand-over disabled Take the lead immediately and enabled it
  again after the three-second pause.
- The leader's administration-page transition worked; access revocation
  replaced the content with the refusal screen.
- No browser JavaScript errors were recorded. `node --check` passed for
  `presence.js`; `git diff --check` passed before this documentation step.

## Scope of the demonstration

These are local fixtures, not a multi-user implementation. They illustrate
state transitions and layout, not transport limits, real authorization,
network recovery or cross-plugin synchronization. The page-change control
switches between existing pages within each prototype; the link below it
opens the other prototype. Cards use illustrative content and fixed placements;
production anchor positioning, collision handling and tooltip propagation
remain implementation work. Disconnect grace and pointer-idle expiry are
advanced explicitly by the fixture controls. No new automated test suite was
introduced for these reversible prototype edits.

This initial review preceded the final acceptance recorded above.
The later phases of #76, including the actual connection, following protocol,
permissions and browser tests on pushed production commits, remain open.

## Header revision

Participants and following now occupy the existing header slot. The header
keeps its original 44 px height on desktop and phone; no second row is added.
Click a participant circle or the following name to open the people panel and
stop following. Take the lead stays inline on desktop and in the people panel
on a phone. The cards switch uses the ERD HoverCardsButton icon in the bottom
zoom toolbar, not in the header or people panel.

Verified both desktop and phone layouts in the browser, measured the 44 px
header, opened the following menu and toggled the bottom cards button: the
personal card disappeared while the leader's card stayed. JavaScript syntax
and whitespace checks passed after this revision.

## Return target and participant popover revision

The loose-frame return control is one Material UI MyLocation icon for the
whole workspace, at its right edge above the bottom controls. It uses the
leader's participant colour, has a tooltip and accessible name, and offers a
30 px desktop or 44 px phone hit area. It is not duplicated in A and B. Clicking
it restores the frame and hides the target without stopping following.

The participants popover opens directly below the avatar group, clamped to
the device edges on a phone. There is no Close button: clicking outside closes
it, while clicking its non-action content leaves it open. Its position is
recomputed after resizing. The prototype navigator is excluded from outside
click handling so that opening a scenario does not immediately dismiss it.

Verified icon-only rendering, leader colour changes, one target across A/B,
return and retained following, desktop and phone placement, and participant
popover anchoring and outside dismissal in the browser. Syntax and whitespace
checks passed. These changes remain in the issue branch; no PR action was taken.

## Context preservation review

Four conflicts with the existing page were reproduced before making changes:

| Action | Before the correction | After the correction |
| --- | --- | --- |
| Open participants while editing a user's job title | A full page render erased the unsaved text. | Presence refreshes only its controls and overlays; the page's inputs and scroll position remain in place. Stopping following and the hand-over timer use the same update path. |
| Press Escape with the change list or a date picker open | The page closed its popup and presence also ended following. | The page handles its own popup first. Escape closes the people panel when it is open; with no popup or input active, it can end following. |
| Scroll over the canvas filters | The return target appeared even though the camera had not moved. | Presence observes wheel events handled by the camera, actual drag changes, zoom buttons and administration scrolling. Filter interaction does not loosen the frame. |
| Toggle cards in the bottom toolbar | The click also reached the canvas and cleared its selection. | Collaboration controls handle their clicks without passing them through to the canvas. |

The correction is confined to `presence.js`; the existing page implementations
and their layout are unchanged. Returning to the leader uses the existing camera
functions without rebuilding the page. A simulated leader page transition still
uses the page's renderer because it intentionally changes the page.

Browser verification covered all 24 presence scenarios and their 44 px headers,
ERD A/B selection and zoom, the virtual list's date picker, the administration
invitation dialog and phone scrolling. For a concrete regression check, type
`Review draft` in Anna's job-title editor, open participants, stop following and
click outside: the input still reads `Review draft` and Save remains available.
The same draft survived a hand-over and its three-second cooldown. On a phone,
the administration panel retained its 157 px scroll offset after stopping.
The earlier canvas screen 1.1 opened without presence controls. No browser
JavaScript errors were recorded; JavaScript syntax and diff whitespace checks
passed before this documentation update. Production integration and its fuller
regression suite remain outside these local fixtures.


## Phase 1 review of the clarified behavior

Chrome exercised the 17 scenarios on both surfaces using desktop and phone frames. The editing walkthrough covered save, validation failure, discard, cancel and hand-over. The two-tab fixture kept the independent editor writable and its simulated pointer samples out of the group. Reconnecting at 8 seconds resumed following. At 15 seconds following ended. Advancing pointer idle time by 10 seconds hid pointers without changing the follow links.

The group-split check expected Olga as the single remaining pointer. Suppressing the split in the script served to the test browser left Ilya and Vera visible and failed that assertion. The original script passed. The mockups use local state, simulated peers and explicit clock advances. Real connections, server write enforcement and load measurements belong to the production phases.

The maintainer accepted the desktop and phone demo on 12 December 2026 and authorized core implementation.

## Settings parity with the local stand

Open [Plugins](index.html?screen=76.9&section=plugins), [Organization](index.html?screen=76.9&section=organization) or [Users](index.html?screen=76.9&section=users) to inspect independent viewing. Use [Following Ilya](index.html?screen=76.2&section=users) to try the same controls while following. The fixture below the device advances the leader from Now to a historical moment, to an A/B diff and back to Now.

These three sections render the core’s PluginsPage, OrganizationPage and UsersPage inside AdministrationPanel. The production AdminCanvas and panel bottom bar provide the camera, zoom buttons, percentage, fit and gestures. The router and server actions use local sample records. Changes stay in memory for the current prototype window. No stand credentials are required.

The prebuilt assets live beside their source in the administration directory. After a change to the core pages or panel, rebuild them from the repository root with `node specs/072-maxitor-core/mockup/administration/build.mjs`. This uses the existing npm installations of maxitor-web/client (esbuild) and maxitor-core/web (React). The historical mockups outside the #76 screens continue to use their own fixtures.

Checked in Chrome against the signed-in stand on each of the three pages at desktop and phone widths. Zoom in changed 100% to 120%, Zoom out restored 100%, and Fit used the content bounds. The bottom bar had 12 px left and bottom insets on both sizes, with 30 px desktop buttons and 42 px phone buttons. The checks also exercised both plugin tabs, plugin details, the invitation-policy dialog, user search, user cards, a dirty job title before following and returning to the leader’s camera. The denied-access fixture is [76.8](index.html?screen=76.8). The production authorization and two-session acceptance cases are still pending.
