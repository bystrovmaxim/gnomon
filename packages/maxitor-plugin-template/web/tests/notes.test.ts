// web/tests/notes.test.ts — what the template's pages decide without a browser (spec 083, FR-001, FR-007 – FR-011):
// a colleague's note marked new after reading again, the note written first, and every refusal said in words.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { runInNewContext } from "node:vm";

import { cardsBounds, inspectReferences, latestFirst, newSince, publicationBody, publishedAnchor, referenceLocator, refusalText, revisionLine, singleDeletion, when } from "../app/[org]/notes/notes.ts";

test("reading again marks the notes the page did not hold; the first reading marks none", () => {
  assert.deepEqual([...newSince(null, ["a", "b"])], []);
  assert.deepEqual([...newSince(new Set(["a", "b"]), ["c", "a", "b"])], ["c"]);
});

test("the note changed last stands first, so a note just written is the first card", () => {
  const notes = [
    { id: "old", updated_at: "2026-11-10T09:00:00.000000Z" },
    { id: "new", updated_at: "2026-11-12T10:15:00.123456Z" },
  ];
  assert.deepEqual(latestFirst(notes).map((note) => note.id), ["new", "old"]);
});

test("every refusal of the template's actions is said in words", () => {
  assert.match(refusalText({ error: "changed_since", changed_by: "Olga", changed_at: "2026-11-12T10:15:00.000000Z" }), /^Olga changed this note on 12 Nov 2026, 10:15 after you opened it\. Your text is kept/);
  assert.match(refusalText({ error: "deleted", deleted_by: "Boris", deleted_at: "2026-11-12T11:00:00.000000Z" }), /^Boris deleted this note on 12 Nov 2026, 11:00\. Your text is kept/);
  assert.equal(refusalText({ error: "nothing_to_publish", revision: 3 }), "Nothing changed since revision 3: there is nothing to publish.");
  assert.equal(refusalText({ error: "no_such_note" }), "This note no longer exists.");
  assert.equal(refusalText(null, 0), "The notes could not be reached. Try again in a moment.");
  for (const reason of ["no_such_item", "moment_not_come", "title_taken", "forbidden", "not_found"]) {
    assert.notEqual(refusalText({ error: reason }, 409), "This could not be done.", reason);
  }
});

test("the cards' grid takes three columns and as many rows as the notes need", () => {
  assert.deepEqual(cardsBounds(7), { x: 0, y: 0, width: 872, height: 3 * 180 + 2 * 16 });
  assert.equal(when("2026-03-05T08:30:00.000000Z"), "5 Mar 2026, 08:30");
  assert.equal(revisionLine({ ref: "v3", title: "First release", release: "2026.11" }), "v3 · First release · 2026.11");
});

// ── Published's head as the accepted mockup of #121 writes it (spec 079, FR-042)

import { publishedLine } from "../app/[org]/notes/notes.ts";

test("Published's head line says who published it, when, the release and how many notes by how many authors", () => {
  const revision = { publisher_name: "Anna Kovaleva", at: "2026-11-10T09:40:00.000000Z", release: "handbook 2026.11" };
  const notes = [{ writer_id: "a" }, { writer_id: "b" }, { writer_id: "a" }];
  assert.equal(publishedLine(revision, notes), "Anna Kovaleva published it 10 Nov 2026, 09:40 · release handbook 2026.11 · 3 notes by 2 authors · read only");
  assert.equal(publishedLine({ ...revision, release: null }, [{ writer_id: "a" }]), "Anna Kovaleva published it 10 Nov 2026, 09:40 · 1 note by 1 author · read only");
});

test("a protected removal has a stable answer distinct from an ordinary content conflict", () => {
  const refusal = { error: "reference_in_use", message: "Private title", target_locator: "opaque" };
  assert.equal(refusalText(refusal, 409), "This note is still in use.");
  assert.equal(referenceLocator(refusal, 409), "opaque");
  assert.equal(referenceLocator({ error: "conflicts", target_locator: "anything" }, 409), null);
  assert.equal(referenceLocator(refusal, 403), null);
  assert.equal(referenceLocator({ error: "reference_in_use" }, 409), null);
});

test("only a separate request can return verified titles, never a hidden count or an earlier refusal", async () => {
  const calls: string[] = [];
  const refusal = { error: "reference_in_use", target_locator: "a+b&?%", title: "Secret" };
  const locator = referenceLocator(refusal, 409);
  assert.ok(locator);
  assert.deepEqual(calls, []);
  const links = await inspectReferences(locator, undefined, async (input, init) => {
    calls.push(String(input));
    assert.equal(init?.cache, "no-store");
    assert.equal(init?.credentials, "same-origin");
    return Response.json({ visible: [{ plugin: "Tasks", title: "Review brief", hidden: "Secret" }], total: 2, hidden: ["Secret"] });
  });
  assert.deepEqual(calls, ["/api/v1/plugins/references/blockers?target_locator=a%2Bb%26%3F%25"]);
  assert.deepEqual(links, [{ plugin: "Tasks", title: "Review brief" }]);
  for (const status of [403, 404, 503]) {
    assert.deepEqual(await inspectReferences(locator, undefined, async () => Response.json({ visible: links }, { status })), []);
  }
  assert.deepEqual(await inspectReferences(locator, undefined, async () => { throw new Error("offline"); }), []);
  assert.deepEqual(await inspectReferences(locator, undefined, async () => Response.json({ visible: [{ title: "Secret" }] })), []);
});

test("a link focuses the exact visible published note at Now only", () => {
  const notes = [{ id: "note-a" }, { id: "note-b" }];
  assert.equal(publishedAnchor("note-b", notes, true), "note:note-b");
  assert.equal(publishedAnchor("note-b", notes, false), null);
  assert.equal(publishedAnchor("note-c", notes, true), null);
  assert.equal(publishedAnchor(["note-a", "note-b"], notes, true), null);
});

for (const view of ["DraftView", "published/PublishedView"]) {
  test(view + " restores the refused review in the same tab without caching inspected links", () => {
    const source = readFileSync(new URL(`../app/[org]/items/[item_id]/${view}.tsx`, import.meta.url), "utf8");
    const hook = source.match(/usePrivateDraft\([\s\S]*?\);(?=\n  const )/)?.[0];
    assert.ok(hook);
    const form = { title: "Review", comment: "Keep this explanation", release: "" };
    const fields = {
      itemId: "item", editing: null, writing: false, text: "", publishing: true, form, choices: {}, conflicts: null,
      rolling: { ...form, to: 1, current: null }, locator: "opaque",
    };
    const restored: Record<string, unknown> = {};
    const setters = Object.fromEntries(Object.keys(fields).map(name => [
      "set" + name[0].toUpperCase() + name.slice(1), (value: unknown) => { restored[name] = value; },
    ]));
    runInNewContext(hook, {
      ...fields, ...setters,
      usePrivateDraft: (key: string, dirty: boolean, snapshot: unknown, restore: (value: unknown) => void) => {
        assert.ok(key.endsWith(":item") && dirty);
        assert.doesNotMatch(JSON.stringify(snapshot), /visible|links|proof|authorization/i);
        restore(structuredClone(snapshot));
      },
    });
    assert.equal(restored.locator, "opaque");
    if (view === "DraftView") {
      assert.equal(restored.publishing, true);
      assert.deepEqual(restored.form, form);
    } else assert.deepEqual(restored.rolling, fields.rolling);
  });
}

test("a refusal leaves the draft and form editable and a corrected attempt uses only the new decision", () => {
  const draft = [{ note_id: "a", state: "deleted" }, { note_id: "b", state: "changed" }];
  const form = { title: "Launch", comment: "Before review", release: " 2.1 " };
  const first = publicationBody("item", form, { a: "overwrite" });
  const blocked = referenceLocator({ error: "reference_in_use", target_locator: "opaque" }, 409);
  assert.ok(blocked);
  assert.deepEqual(form, { title: "Launch", comment: "Before review", release: " 2.1 " });
  assert.equal(singleDeletion(draft), "a");
  assert.equal(singleDeletion([...draft, { note_id: "c", state: "deleted" }]), null);
  assert.deepEqual(draft, [{ note_id: "a", state: "deleted" }, { note_id: "b", state: "changed" }]);
  form.comment = "After review";
  assert.deepEqual(publicationBody("item", form, { a: "give_up" }), {
    item_id: "item", title: "Launch", comment: "After review", release: "2.1", resolutions: [{ note_id: "a", choice: "give_up" }],
  });
  assert.equal(first.comment, "Before review");
  assert.deepEqual(first.resolutions, [{ note_id: "a", choice: "overwrite" }]);
  assert.equal(publicationBody("item", form, null).resolutions, null);
});
