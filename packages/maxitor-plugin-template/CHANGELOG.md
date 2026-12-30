# Changelog

All notable changes to the Maxitor plugin template are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## 0.23.1 — 2026-12-30 15:54

### Fixed

Clearing every change type or author in Notes now shows an empty result. Reset the filters to see all notes again. A draft comparison still detects a change in state when the text stays the same. The change list shows the note text without an internal state prefix.

## 0.23.0 — 2026-12-29 18:01

### Changed

Notes checks the original installation when saving a note, publishing a revision or handling an invitation. After [permanent removal](README.md#remove-notes-with-a-subscriber) a new installation starts without the earlier items, drafts and revisions. Disabling still preserves them. Deploy with Maxitor 4.28 and SDK 2.5.

## 0.22.0 — 2026-12-20 23:47

### Added

A linked note stays published when someone removes it from a draft or chooses an older revision without it. Notes explains why the change is blocked and lets the editor open the sources they may read. If Maxitor rechecks access while the editor is reviewing a link, the comment stays in the same tab. Once the last attachment is removed, the editor can publish the saved draft. Editing the note's text still works while it is linked.

The template shows [how to protect a published note](../../docs/plugins/protected-references.md#make-an-owner) with Maxitor 4.27 and SDK 2.4. During an upgrade, pause writes and register the existing published notes before reopening the installation. A restored note with a reused key starts a new lifetime. Old links cannot silently open it. ([#140](https://github.com/bystrovmaxim/gnomon/issues/140))

## 0.21.0 — 2026-12-17 01:55

### Changed

A [draft edit](../../docs/extensions/events/journal.md#identify-an-edit-in-notes) now identifies the member who saved it, the note and the item containing it. The event keeps the member name and item title at the time of the edit. Notes leaves out the draft text and sends nothing for an unchanged save or a rejected edit. [Check the upgrade](../../docs/plugins/compatibility.md#moving-an-installation-to-delivery) against SDK 2.1.0 and events 1.4.0 before switching writers. ([#95](https://github.com/bystrovmaxim/gnomon/issues/95))

## 0.20.0 — 2026-12-17 01:03

### Added

The organization journal now records when someone creates, edits or deletes a note in a draft, discards a change, publishes a revision or restores an earlier publication. These events carry no note text, identifiers of private drafts or revision comments. Saving the same text twice leaves one entry. Ordinary subscribers still receive only the two public item events. ([#95](https://github.com/bystrovmaxim/gnomon/issues/95))

## 0.19.0 — 2026-12-16 02:06

### Changed

Notes 0.19.0 requires Maxitor 4.23, SDK 2 and the events extension. Its format 5 passport offers item creation and rename events. A subscriber can read the item id and original titles. Saving the same title twice publishes one change. The text of a note stays in Notes.

Notes can also receive an accepted invitation from the core. A private organization counter increases once per event, even when the worker retries after losing the reply. The counter contains no personal data. The [receiver example](README.md) shows how the SDK commits the count and receipt together. ([#95](https://github.com/bystrovmaxim/gnomon/issues/95))

## 0.18.1 — 2026-12-16 01:28

### Added

The Notes wheel now includes `maxitor_notes/event-contract.json`. A reviewer can see the typed fields of `ItemAddedEvent` and `ItemRenamedEvent` and verify the digest against the plugin graph without starting Notes. Both events remain local. The wheel contains frontend sources and excludes local `_web` output. ([#95](https://github.com/bystrovmaxim/gnomon/issues/95))

## 0.18.0 — 2026-12-12 21:28

Notes can recover unsent edits after another person takes the lead. Returning to the original item restores the private note, publication or rollback form. Notes web is 0.12.0. ([#76](https://github.com/bystrovmaxim/gnomon/issues/76))

## 0.17.0 — 2026-12-12 21:13

Published notes and revisions can show the leader’s card during a shared visit. Draft checks the viewer’s own saved changes before sharing an identity. Historical comparisons use the selected pane’s moment. Notes web is 0.11.0. ([#76](https://github.com/bystrovmaxim/gnomon/issues/76))

## 0.16.0 — 2026-12-12 20:08

Notes supports following on Maxitor 4.14. Each mutation checks the current tab before changing data. Draft and Published honor read-only mode, and the editor can save or discard a private change before joining a colleague. Notes web is 0.10.0. ([#76](https://github.com/bystrovmaxim/gnomon/issues/76))

## [0.15.1] — 2026-11-19

Published comparisons refresh their actual note content when B follows Now. The latest publication, its scale marker and its bars can arrive together without reloading the page; A and manually selected B dates retain their historical content. Comparison stays read only. A regression exercises the real refresh hook for ordinary, Diff and Side by side views.

Draft's state counts and Published's Changes filter use the graph viewer's production SVG supplied by the core. Added, Changed, Removed and Unchanged keep their signs even when the selected interval contains none of that status. The template now requires Maxitor 4.12, which provides the shared status components; its frontend is 0.9.1.

## [0.15.0] — 2026-11-12

### Added

- **Published and Draft on the time scale.** Their history is format 2: bars from their reading actions over a stretch, at `history/list_published_notes` and `history/list_note_draft`; their publications as points of two kinds, `published` purple and `rollback` red, one size and no flags; a card of blocks; Draft offers Diff and Side by side too. ([#98](https://github.com/bystrovmaxim/gnomon/issues/98))
- **Roll back.** `RollbackPublicationAction` publishes the notes of a past revision again as the next one, naming it in `revision.back_revision`; a note it held is opened again, one it did not is closed, the revisions between and every draft are untouched. Published offers it exactly on a past publication, asks for a title and a comment and says what it changes against now, then returns the screen to now. ([#98](https://github.com/bystrovmaxim/gnomon/issues/98))
- **A note says who and when.** Every card on Published and Draft shows its writer's disk with the name and under it the time, each cut short in a narrow card and said whole on hover; a published one always shows its writer and the time of its last change in its head, and `Last change by <person>` under its text. In a comparison a step's change card stands beside its note, and Draft brings the step into view as Published does. ([#98](https://github.com/bystrovmaxim/gnomon/issues/98))
- **Comparing.** In Diff and Side by side each note wears what happened to it between A and B — its halo, the rest faded while the changes paint —, the filter's Changes comes first, the notes B lost stand faintly in Diff, the stepper walks the changes grouped by author with each one's card, and the pill counts them. ([#98](https://github.com/bystrovmaxim/gnomon/issues/98))

### Changed

- **Draft and Published as their mockup draws them.** Published's head is the revision's ref, its title, who published it and when, its release, how many notes by how many authors, and `Your draft: N`; publishing opens Published; the filters Written and Last change are read on the server, beside the table's columns of the same names. ([#98](https://github.com/bystrovmaxim/gnomon/issues/98))
- `requires.maxitor` is `>=4.11,<5`, and `maxitor-plugin-sdk` `>=1.9`.

## [0.14.0] — 2026-11-12

### Changed

- **Its section is entered.** `navigation.yaml` is navigation format 4: Notes says `opens: enter`, so the left panel holds the items only with Notes at its head, and an item says `opens: expand`, so its two pages appear under it inside that level. The plugin needs Maxitor 4.10, the first core that reads format 4. ([#122](https://github.com/bystrovmaxim/gnomon/issues/122))
- **Draft before the first publication.** Its head says nothing is published yet instead of naming a revision that does not exist. ([#122](https://github.com/bystrovmaxim/gnomon/issues/122))

## [0.13.0] — 2026-11-12

### Added

- **A draft of my own over everyone's published notes.** An item has two pages: Draft, the changes of the person who opens it, and Published, everyone's notes as the latest revision holds them, read only, with the Authors filter. A new note, an edit or a deletion — of any note — waits in the person's draft, one `note_change` row per person and note with its state (new, changed, deleted) and the text and revision it was made over; the published notes change only when a draft is published. A changed note marks its words inside one text (`diff`, `diffWords`); the State filter fades a state with nothing in it; each change is reverted after one question. Publish takes the whole draft as the next revision with a title, a comment and an optional release; a change whose published note now reads otherwise or is deleted is a conflict, shown on the draft before publishing and listed in the dialog with both texts, and is overwritten or given up note by note — an overwrite of a deleted note restores it. Draft and Published read at any moment; a moment not written as one is refused by name (422), not answered with a failure. The item's Notes page and its `/draft` page are gone: Draft is at `/items/{item_id}`.

## [0.12.0] — 2026-11-12

### Added

- **Its pages now.** An item's notes lie on the canvas as cards or a table, the note written last first; "New note" writes in a dialog; a card edits its note and says a conflict in words, keeping the text; deleting asks once; a page at now reads again when "now" moves and marks a colleague's note new. Published notes shows the revision in force with its number, title, comment and release; Draft a card per change since it, and publishing from a dialog. On a phone a note's actions are a sheet behind ⋯ and the dialogs sheets. `web/tests/notes.test.ts` holds the rules the pages decide. Its pages 0.6.0. ([#102](https://github.com/bystrovmaxim/gnomon/issues/102))

## [0.11.0] — 2026-11-12

### Changed

- **Its pages give their history in their code.** The notes page gives its reading action, milestones and card, the published notes their milestones and card, the draft no comparison; `navigation.yaml` is format 3, the tree only, with no room. It requires Maxitor `>=4.7,<5`. Its pages 0.5.0. ([#116](https://github.com/bystrovmaxim/gnomon/issues/116))

## [0.10.0] — 2026-11-12

### Changed

- **Its frontend travels as sources, and Maxitor builds it.** The passport is format 3 with `frontend.source: maxitor_notes/web`; the wheel carries `web/` without `node_modules`, `.next` and `.npmrc`, and no built site — `copy-build.mjs` and `_web` are gone. It requires Maxitor `>=4.5,<5`, the first core that builds frontends; `maxitor plugin build . --core 4.5.0` builds it as the installer will. Its pages 0.4.0. ([#110](https://github.com/bystrovmaxim/gnomon/issues/110))

## [0.9.1] — 2026-11-12

### Changed

- **Its pages look like the mockup.** The writers in the filter carry their initials in a disk of one palette colour each; the notes show as cards in a grid by default, or as a table; an item with no notes and the section's own page say so in an empty state instead of bare text. Its pages 0.3.1.

## [0.9.0] — 2026-11-11

### Changed

- **Its notes page draws its controls in the shell.** The page reads the item's writers itself and gives them to the shell's filters, with the choice of a list or a table in the bottom bar; `navigation.yaml` is format 2 and declares no controls, and the plugin needs Maxitor 4.4 and `maxitor-plugin-sdk` 1.5. A test checks that its pages keep the shell's boundary. Its pages 0.3.0. ([#109](https://github.com/bystrovmaxim/gnomon/issues/109))

## [0.8.0] — 2026-11-11

### Changed

- **Its pages live in Maxitor's frame.** The frontend is built with `@maxitor/panel` and `@maxitor/tokens`, and its build travels in the wheel. The notes page opens in the core's right panel and shows an item's notes as cards or a table by the view switch, of the writers the writer filter keeps, both drawn by the core from `navigation.yaml`; Published notes and Draft open there too and say what they will show. The pages draw no frame, header, background or control of their own. A list or a filter the navigation reads is one of the template's actions, as Maxitor now checks. ([#74](https://github.com/bystrovmaxim/gnomon/issues/74))

## [0.7.0] — 2026-11-11

### Added

- **Its own items.** What notes are written on is the template's own table `item`, like a folder: a title in one organization, unique among its items now, versioned like the notes. `AddItemAction` adds one and `RenameItemAction` renames it with the moment the member saw, refusing a change someone else made after it; both write typed events, "item added" and "item renamed". `ListItemsAction`, at `/lists/list_items`, lists the items at a moment by title and in parts: the source of the tree's list node. A note and a revision carry a key to their item, and are refused for an item that is not one of the organization's. ([#103](https://github.com/bystrovmaxim/gnomon/issues/103))

### Changed

- **Its own nodes in the tree.** `navigation.yaml` holds one section, "Notes", in the root of the tree; under it one node per item, and under every item its pages Notes, Published notes and Draft. Nothing hangs under a node of the core: the core has no items. No description of the template speaks of a catalog. ([#103](https://github.com/bystrovmaxim/gnomon/issues/103))

## [0.6.1] — 2026-11-11

### Changed

- **Its README** leads to the step-by-step tutorial written on this template, and says what runs now: its backend in its own container behind Maxitor's gateway. ([#99](https://github.com/bystrovmaxim/gnomon/issues/99))

## [0.6.0] — 2026-11-11

### Changed

- **The core's roles, the core's keys.** The template declares no roles: every action checks the core's `member`, which the gateway's token carries for every active user of the organization; `reader` and `editor` are gone. It checks the token by the core's JWKS (`MAXITOR_CORE_JWKS_URL`) instead of a public key file, and answers a missing role with 403 and another organization's object with 404. On the local stand Maxitor's runner starts it in a container of its own, and its API answers through the gateway at `/p/notes/api/<organization>/…`. ([#75](https://github.com/bystrovmaxim/gnomon/issues/75))

## [0.5.0] — 2026-11-11

### Added

- **Every past moment, and not the future.** Every reading action reads at the watermark or at the moment given, through the SDK's moment condition; a moment later than the watermark is refused with the watermark. A test reads the SQL of every reading method and refuses one without the condition or the organization. ([#97](https://github.com/bystrovmaxim/gnomon/issues/97))
- **Editing and deleting a note**, `EditNoteAction` and `DeleteNoteAction`, each with the moment the editor saw: a note changed by someone else after it is a conflict naming who and when, and a deleted note cannot be edited; nothing is written by a refusal. Refusals are `NotesRefusalError`, with their HTTP status. ([#97](https://github.com/bystrovmaxim/gnomon/issues/97))
- **Published revisions.** `PublishNotesAction` publishes an item's notes as its next number with a title, a comment and an optional release; the published notes and the draft are read at any moment. The table `revision` joins `schema.yaml`, and its publisher's key `foreign-keys.yaml`. ([#97](https://github.com/bystrovmaxim/gnomon/issues/97))
- **The data of the core's time scale.** The notes page's reading action answers its bars over a stretch; the folder `history/` answers the milestones — the revisions, the draft last — and a milestone's card. The passport declares the comparisons its pages can draw, and `navigation.yaml` the item's notes, published notes and draft with their history. ([#97](https://github.com/bystrovmaxim/gnomon/issues/97))

### Changed

- **The documentation moved** to the repository's `docs/plugins/`: the plugin concept and versioned storage, which now shows its pattern on the notes. ([#97](https://github.com/bystrovmaxim/gnomon/issues/97))

## [0.4.0] — 2026-11-10

### Changed

- **The template declares its table and carries no SQL.** `schema.yaml` replaces `migrations/0001_note.sql`, `migrate.py` and the ledger of migrations; the passport is format 2. Maxitor deploys it as the schema `notes_0_4_0` with the user `plg_notes_0_4_0`, which sees nothing but that schema. ([#82](https://github.com/bystrovmaxim/gnomon/issues/82))
- **It reaches the core only through the core's functions**: the change time under the organization's lock, the watermark, membership by the address and a writer's name at a moment. Its `foreign-keys.yaml` keeps one key, a note's writer to the core's user of that account. ([#82](https://github.com/bystrovmaxim/gnomon/issues/82))

## [0.3.0] — 2026-11-10

### Changed

- **The checks of a plugin's files live in `maxitor-plugin-sdk`.** The JSON schemas and `plugin_check.py` left the template's `checks/` for the SDK, which the template now depends on; its tests import them from there, and `maxitor plugin check . --core 4.0.0` decides it against a core.
- **The passport names its SDK.** `sdk: 1` is the major version of `maxitor-plugin-sdk` the plugin is built with; a core built with another refuses it.
- **The notes read the core's organizations from its own schema.** The storage reads `organization.organization`, `organization."user"` and `user_versions`, the tables of Maxitor's core.

## [0.2.0] — 2026-11-09

### Changed

- **Each action of `notes` decides access in its own `@access_decide`.** Before any of its steps runs, an action asks whether the person of the token belongs to the organization of the address. A stranger gets `FORBIDDEN_OBJECT`, which does not tell whether the organization exists; HTTP still answers `403`, and the answer now names the step that refused. The graph shows the check beside the role check, and `check_access_decide` answers the same question without running the action. The main step looks the organization's id up again, and refuses the same way if the membership ended in between.
- **The plugin concept** (`docs/plugins.md`, section 6.6) says who answers what: the role in `@check_roles`, the organization and the object in one `@access_decide`, the work in aspects. The example in section 12 follows it.

## [0.1.0] — 2026-11-09

### Added

- **The plugin `notes`**, a small plugin with every part a Maxitor plugin has: a passport, tree nodes with their controls and room behaviour, cross-plugin foreign keys declared by names alone, a migration creating `note` and `note_versions` by versioned storage, an AOA backend and Next.js pages that keep every view setting in their address.
- **The backend** writes a note and its version in one transaction under the organization's lock, reads only version tables at one moment, accepts only the core's EdDSA token issued for this plugin, takes the organization from the address and checks membership in it before touching its data.
- **The checks** Maxitor's installer makes on a plugin's own files: JSON schemas of the passport, `navigation.yaml` and `foreign-keys.yaml`, and the rules across fields — the version equals the package's, no dependency cycle, unique node ids and addresses, path parameters defined above their node, controls on parameters of their own.
- **The documentation** of the plugin concept and of versioned storage, in `docs/`.
