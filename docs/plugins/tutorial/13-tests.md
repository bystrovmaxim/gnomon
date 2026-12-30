# 13. Tests

These checks start with chapters 3–6 and include the [two-tab visit from chapter 12](12-presence-and-following.md).

The template's recording connection records every statement and answers from a script, so a test can inspect the SQL a method writes. The receipt and removal exercises also use disposable PostgreSQL databases. Frontend unit tests and browser checks verify the page's controls and canvas behavior as well.

What a plugin must prove so far:

1. **Every reading reads at a moment and in one organization.** `test_reading_sql.py` reads the SQL of every reading method and refuses one without the moment condition or the organization.
2. **A draft is one person's, and the past never changes.** `test_notes_changes.py` writes a change, keeps its base through a second edit, reverts it and reads the draft at a moment; the query names the person, so nobody else's change is read. `test_revisions.py` reads Published at a past moment from the revision in force then.
3. **A conflict loses nothing, and it is found by value.** `test_draft_rules.py` decides every state against the published note: a change over the published text applies, one over another text is a conflict with both sides, and a change whose own text was published has nothing left to do; `test_revisions.py` publishes with the conflict list, an overwrite, a given-up change and a restored note, and refuses an empty draft in words.
4. **A note stands only on an item of its organization.** `test_items.py` writes a note, a revision and a rename on an item that does not exist and on another organization's, and each is refused before anything is written; a title another item has is refused only after the organization's lock.
5. **Only the core's token for this plugin passes.** `test_app.py` sends a token for another plugin, one signed with another key and one with the role `service`, and gets 403 for each:

<!-- quote: packages/maxitor-plugin-template/tests/test_app.py -->
```python
        assert call("io.github.acme.tags", ["member"]) == 403
        assert call("io.github.bystrovmaxim.notes", ["member"], Ed25519PrivateKey.generate()) == 403
        # The plugin itself, with no person, is not a member: its role does not open a person's page.
        assert call("io.github.bystrovmaxim.notes", ["service"]) == 403
        # A member passes the role; the organization's decision reads the core's tables, empty here: not found.
        assert call("io.github.bystrovmaxim.notes", ["member"]) == 404
```

6. **Its place in the tree holds.** `test_navigation.py` runs Maxitor's own check of `navigation.yaml` on a copy of the plugin: the template passes, and every fault of chapter 7 — a list reading an action the plugin does not have, a parameter no list node above defines — is refused with its reason.
7. **Its pages lie in the shell.** `test_shell.py` runs the same check over the copy's pages: the template's pass, and a page that steps out of the shell of `@maxitor/panel` is refused by its file and line:

<!-- quote: packages/maxitor-plugin-template/tests/test_shell.py -->
```python
def test_a_page_that_places_an_element_fixed_is_refused(plugin) -> None:
    page = _with_web(plugin) / NOTES_PAGE
    page.write_text(page.read_text(encoding="utf-8") + 'const banner = { position: "fixed" };\n', encoding="utf-8")
    assert any("an element placed fixed lies over Maxitor's frame" in problem for problem in check_plugin(plugin))
```

This rejects a plugin's own fixed-position element. Controls declared through `PanelPage.layers`, `filters`, `bar` and `actions`, and the core's `Dialog`, are supported shell APIs. The page must not recreate their placement inside its canvas.

8. **Its frontend builds the way Maxitor builds it.** `maxitor plugin build` runs the installer's own step: the core's `@maxitor/panel` in place of the plugin's, only packages on the core's npm list, no network while the plugin's code runs. The plugin's CI runs it with the core at the lower and at the upper bound of `requires.maxitor`; the template's CI does both — the check run with the checkout's core, the job `template-lower-bound` with the newest release of the lowest minor the range allows:

```bash
uv run --all-extras maxitor plugin build packages/maxitor-plugin-template --core 4.29.0
```

9. **Its filters read the address the way the shell writes it.** A range of dates is `from..to` with bounds that may move with today; a test of the page's filtering reads `?written=now-30d..now` on a fixed day and expects exactly the notes of those 30 days, and a note with no date only while both ends are open — `inRange` of `@maxitor/panel` gives the same answer the core's test list relies on:

```ts
import { inRange, readRange } from "@maxitor/panel";
assert.equal(inRange("2026-09-01", readRange("now-90d..now"), "2026-11-10"), true);
```

10. **Its pages give their history, and its tree holds nothing else.** `test_history_data.py` reads the history each page gives in its code and the passport's comparisons; `test_navigation.py` adds `history` or `room` to a page's node and sees it refused by name.

11. **Its pages work now, by the rules of the draft.** `web/tests/draft.test.ts` proves that the State filter keeps what it chooses and fades a state with nothing behind it, that the change made last stands first, that only a change meeting someone else's publication is a conflict and its choice says what it does, and that Published marks the state each note waits in; `web/tests/notes.test.ts` proves the refusals' words. The core's browser check walks 1.6 on the stand: the draft is private until published, the states and reverts, publishing as one revision with its release, Published's marks and Edit in the draft, the State and Authors filters, on a desktop and at 375 px.
12. **Its history keeps its promises, and a rollback loses nothing.** `test_history_data.py` validates the milestones and cards against `history-2.schema.json` — the kinds `published` and `rollback`, one size, no flag — and reads the setups each page gives; `test_revisions.py` rolls back to a past revision as a new one naming it, opens again a note the item no longer publishes, touches no draft and no revision between, and refuses a revision that is not older than the one in force; `web/tests/compare.test.ts` compares the notes at two moments for Diff and for each side of Side by side. The core's browser check walks the scale on Published: two purple publications, Roll back exactly on v1, and a red v3 after them.

```bash
node --experimental-strip-types --test packages/maxitor-plugin-template/web/tests/*.test.ts
```

13. **A viewer cannot write.** Test the active tab, a following tab, an old revision and an unavailable write check. Refused calls must leave storage unchanged. Verify the independent tab can still save. Confirm local draft recovery without sending draft storage, passwords or codes to another person.
14. **Shared feedback stays local.** In the two-session browser check, send the same `useNotify` message twice. Expect one source-labelled card, no copy on the other screen and a fresh card after dismissal. Try a forged owner and a message from another window. Neither can create a notice. See the [API reference](../core-api.md) and [ownership rules](../responsibilities.md).
15. **Page pills belong to the shell and preserve the address.** If a page uses the [chapter 8 example](08-the-page.md#create-page-pills-through-the-core-api), verify selection, counts, keyboard navigation, reload and Back. Table writes `view=table`. Cards removes the default parameter. In the past and A/B, switching views preserves the selected moments. Verify zero and omitted counts separately.

## Verify the catalog choice

Repeat [chapter 8’s filter exercise](08-the-page.md#choose-a-filter-before-drawing) with the [catalog](../../design-system/README.md) and the approved screen at matching sizes. Try a desktop at 1360 × 840 and a phone at 375 × 812. Record the entry ID, state, viewport, reviewed revision, expected result and actual result for each applicable case in the [review record](../../design-system/review.md#keep-the-evidence-with-the-feature).

- **Filter selection.** In `panel.choice-filter`, switching off Mina Park removes her card. Clearing the search leaves the selection in place. In **Empty**, clearing filters restores all ten cards. In an installed Published page, switch off every author. The address contains `author=` and no notes match. Restore every author and check that the parameter disappears.
- **Missing status.** Open `panel.status`. The sample has no removed note. Check that the **Removed** label fades and its disk keeps the minus sign. Switching the row off dims the entire row. In a disposable copy, remove the sign from one absent row. Confirm the sign check fails and restore the row before continuing.
- **Focus.** On a phone open `panel.overlays`, then **Filters** and **From**. Press Escape to return to **From** and again to return to **Filters**. In a comparison open the change list and press Escape. Focus returns to its toggle.
- **Canvas.** Pan and zoom one side of a comparison. Check that one field of dots moves with its content while the fixed controls and the other side keep their positions. Repeat with touch.

The [status tests](../../../packages/maxitor-panel/tests/status-disks.test.ts) check the production paths and the generated mockup. The [placement](../../../packages/maxitor/maxitor-core/web/scripts/design-system-placement.mjs) and [background](../../../packages/maxitor/maxitor-core/web/scripts/design-system-backgrounds.mjs) checks exercise the running controls. Compare any affected consumers and record fresh approval for changed cases. See the [stand instructions](../../how-to/run-the-core-locally.md#check-it-in-a-browser).

## Exercise the shell controls

Measure the pill group's bounding box and computed font size before a real canvas gesture. On desktop, pan horizontally and vertically; on a phone, use a touch swipe. Assert that the canvas transform actually changed, then assert that pill x/y/width/height stayed within one pixel and the font size stayed equal to its starting value. Zoom in and out and repeat those assertions. Run this for the normal view and each visible A/B panel. A test that only checks `position: fixed` cannot detect a control inside a transformed ancestor.

The core's [camera regression](../../../packages/maxitor/maxitor-core/web/scripts/audit-core-pills.mjs) demonstrates this against administration pages; its 14px font assertion is specific to administration. Use your page's unchanged core styling as the reference, rather than forcing every plugin to that number. Demonstrate the failure by putting the group inside the transformed scene: the next pan must fail the position assertion. Restore the shell ownership afterwards. The [core pill tests](../../../packages/maxitor-panel/tests/pills.test.ts) also cover keyboard behavior and writing the declared query parameter.

An editing dialog opened after zooming must retain its normal field and button sizes. A contextual button must move with its card; a page-wide action must remain in the shell. Test these placements independently from their shared button appearance.

## Exercise the Follow contract

Run the [two-tab example](12-presence-and-following.md#run-the-same-write-in-both-tabs) from the checkout. Use the same account, payload and organization in both tabs. Check the stored value after the refusal, before the independent edit. The second edit must succeed while the first tab still follows. Retry the first write to catch accidental unlocking. The test also checks that invalid plugin versions pause the visit and that a failed record check hides only that record.

The [Notes route test](../../../packages/maxitor-plugin-template/tests/test_app.py) sends a signed member token to all eight mutating routes, including publication, revert and rollback. It simulates both a read-only decision and an unavailable core. Each request must return HTTP 403 before the action acquires a database connection. Use two people who can open the same item but have different private drafts. An anchor visible only to its author must stay out of the recipient’s messages.

For the browser pass, follow the [two-session checks](../../../specs/088-presence-following/quickstart.md). Compare dialog pixels while typing, scrolling and clearing. Expect zero differing pixels and no writes from the passive view. Check a reload, independent pan and return, both comparison panes and a restricted destination. Keep the plugin’s own tests separate from the core’s browser checks.

## Run them

```bash
uv run --extra dev pytest packages/maxitor-plugin-template/tests -q
```

The command must exit successfully. A skipped permission check needs investigation even if the remaining tests pass.

## Event receivers

Use a local Docker context without database overrides. The fixtures create temporary organizations and sign worker requests independently of browser access. From the checkout root run these checks.

```sh
uv run --extra dev pytest -c pyproject.toml -q packages/maxitor-plugin-template/tests/test_invitation_receiver.py
uv run --extra dev pytest -c pyproject.toml -q packages/maxitor/maxitor-core/tests/test_journal_grants.py
uv run --extra dev pytest -c pyproject.toml -q packages/maxitor/maxitor-core/tests/test_plugins_tokens.py
```

The Notes test rejects a reader token and a worker for another organization. It forces a rollback after claiming a receipt. Neither the count nor the receipt may survive that failure. After repair, A, A, B and a late A produce counts 1, 1, 2, 2. Birch stays at zero. The grant checks reject stale reviews and old proofs. A direct call carries the same user to a declared dependency. A service acting on an event cannot exchange its delivery identity for a member's access.

On the [isolated example](../../extensions/events/setup.md#run-an-isolated-example), run both groups from the same shell.

```sh
uv run --extra dev python "$HOST" check --root "$RUN_DIR" --group examples
uv run --extra dev python "$HOST" check --root "$RUN_DIR" --group journal
```

Read `examples.json` for the original and wildcard receiver behavior, including the extra optional field. Check `journal.json` for the four ids, the later plugin, editor fields, repeated invitation and both organization counts. Finish with [recovery and teardown](../../extensions/events/operations.md#reproduce-the-operator-check).

## Test organization removal

Start with the [Notes write checks](../../../packages/maxitor-plugin-template/tests/test_items.py). From the repository root, use a local Docker context and a shell without database overrides.

```sh
uv run --frozen --extra dev pytest -q packages/maxitor-plugin-template/tests/test_items.py \
  -k 'each_save_rechecks or waiting_on_the_writer_lock'
```

The first test changes the selected installation, release or enabled period while a request waits for the organization lock. The storage transaction must check the original credential again after taking the lock. The PostgreSQL test holds a real request for **Original** across a change of installation. Expect 403 or 404 and no item or history row. A new request for **New** succeeds with 200.

### Run the packaged exercise

Use a clean checkout with Git object `a8c282dd`, the pinned AOA submodule, Python 3.12, uv, Node 22, npm and Docker on a local Unix socket. Leave host and database overrides unset. The [test host](../../../packages/maxitor/maxitor-core/tests/events_host/stand.py) builds the wheels and frontends, provisions PostgreSQL 16 and uses its own organizations and administrator sessions. Use a fresh directory for each run. Keep these tests away from any existing stand or user data.

Run this block in Bash from the checkout root. The exit handler stops the private stand even if a check fails. The report stays in the printed directory.

```bash
(
  set -eu
  git cat-file -e 'a8c282dd^{commit}'
  uv sync --frozen --all-extras --all-packages
  HOST=packages/maxitor/maxitor-core/tests/events_host/stand.py
  RUN_DIR="$(mktemp -d)"
  echo "$RUN_DIR"
  .venv/bin/python "$HOST" prepare --root "$RUN_DIR"
  trap '.venv/bin/python "$HOST" stop --root "$RUN_DIR"' EXIT
  .venv/bin/python "$HOST" run --root "$RUN_DIR" -- maxitor setup --profile "$RUN_DIR/events.yaml"
  .venv/bin/python "$HOST" start --root "$RUN_DIR"
  .venv/bin/python "$HOST" check --root "$RUN_DIR" --group removal
  test -s "$RUN_DIR/removal.json"
)
```

Open `removal.json` and inspect `actual` in all four results. A missing result means the exercise is incomplete.

| Result | What to verify |
| --- | --- |
| `review` | A disabled required plugin still blocks removal. Two optional connections disappear while two independent records survive. |
| `obligations` | A protected note blocks both parties until release settles. Under `sender`, expect `behind_head=1`, `awaiting_acknowledgement=1` and `saved=2`. The [Notes example](../../../packages/maxitor-plugin-template/README.md#remove-notes-with-a-subscriber) explains the two refusals. |
| `isolation` | Compare `before` and `after` for both managed releases. Every scoped count ends at zero. Beta keeps the matching keys, `backup_unchanged` is true, `external_batches` is zero and `fresh_installation` is true. |
| `recovery` | In the operation list, find one `RemovePluginAction`, a pickup, three takeovers and one `CompletePluginRemovalAction`. A missing count gives `unknown`. A changed layout gives `held`. |

For your own plugin, list each version that has stored this organization’s data. Include version tables, drafts, event receipts and protected links in the inventory. Check each write path under the same transaction lock, including delivery and recovery. Confirm that another organization can still write and that external data remains with its owner.

Continue to [15. In an organization](15-in-an-organization.md#remove-a-plugin) for the administrator exercise. See [17. Depending on another plugin](17-depending-on-another-plugin.md) for connections, event receivers and receipts.
