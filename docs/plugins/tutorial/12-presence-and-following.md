# 12. Presence and following

Continue from [11. Comparing](11-comparing.md). In this chapter Anna shows Boris a Notes item, visits Users and comes back. Boris can explore the shared view while a second tab keeps its own page and edit permissions.

## Try the visit

Use a test organization with Notes enabled, an item both people can open and two separate browser profiles. For the first pass give both people access to Settings → Users. Sign in as Anna in one profile and as Boris in the other.

1. Open the same Notes item in both profiles. In Boris’s profile open a second workspace tab for independent edits. In his first tab select Anna’s circle in the header and choose **Follow**. A person appears once even with several tabs. Only the linked tabs see one another’s pointers. Anna gets a notice that stays until she dismisses it.
2. In Anna’s tab open **New note** and type a sentence. Boris sees the eligible text as Anna types. His copy is passive. Closing the dialog removes it on both screens. The visit creates no draft for Boris.
3. In Anna’s active tab open **Settings → Users**. Boris’s following tab moves there too. Pan or zoom in his tab to look elsewhere, then use the target beside the zoom controls to return to Anna’s latest view. Try a refresh. Reconnecting within 15 seconds keeps the link.
4. In Boris’s independent tab open Users and change his job title. His following tab stays read-only. Return to Notes in Anna’s tab. Only Boris’s following tab goes back. Choose **Stop** to navigate independently again. **Take lead**, when available, instead makes Boris the leader of the group.
5. Repeat with a member who can read the item but cannot open Users. That member stays on Notes during the visit to Users. No restricted address, record or input reaches their browser. Following resumes automatically on Anna’s return.

## Run the same write in both tabs

Run this from the repository root. The [walkthrough test](../../../packages/maxitor/maxitor-core/tests/test_follow_walkthrough.py) opens three WebSocket connections against the core’s HTTP application. It uses in-memory accounts, a local Notes responder and the actual Users action. It does not change your stand.

```bash
(
  cd packages/maxitor/maxitor-core
  uv run --locked --all-packages --all-extras python -m pytest -q tests/test_follow_walkthrough.py
)
```

The test opens `/notes/items/ledger` and follows Anna to `/core/settings/users`. Both requests use Boris’s login, his organization user ID and the title `Editor`. Only the tab binding and its current mode revision come from the individual tab.

<!-- quote: packages/maxitor/maxitor-core/tests/test_follow_walkthrough.py -->
```python
    def change_title(binding, state):
        return w.client.post(
            "/api/v1/organizations/users/job-title",
            json={"code": "acme", "user_id": shared["self"], "job_title": "Editor"},
            headers={"x-maxitor-tab": binding, "x-maxitor-tab-revision": str(state["mode_revision"])},
        )
```

| Caller | Response to `POST /api/v1/organizations/users/job-title` | Stored title |
|---|---|---|
| Boris’s following tab | HTTP 403 with `{"error":"following_read_only"}` | Still empty |
| Boris’s independent tab | HTTP 200 with `user.job_title` equal to `Editor` | Editor |
| Boris’s following tab, retried | HTTP 403 with the same error | Editor |

The other cases exercise a plugin that cannot confirm a record and a plugin that initially reports an unsupported contract. The core withholds the record or pauses the visit at the last accessible page. A valid response lets the visit continue.

## Let the panel carry the view

The workspace owns the socket, active tab, group and history. Use the standard document and canvas. Notes also registers recovery for editors so the former leader can recover unsent work after a handover.

<!-- quote: packages/maxitor-plugin-template/web/app/layout.tsx -->
```tsx
export default function RootLayout({ children }: { children: ReactNode }) {
  return <PanelDocument draftRecovery build={version}>{children}</PanelDocument>;
}
```

`MaxitorCanvas` handles pan, zoom and return. Each comparison side has its own camera. Ordinary dialogs, menus and supported form controls share a passive preview through the same panel. A plugin does not need a socket, a copy of the overlay or a per-window message handler. Mark a sensitive region with `data-follow-private` and use the correct password and one-time-code input semantics. Keep persisted private drafts, credentials and recovery data out of shared values. A custom drawing needs a stable way to locate its records.

## Guard every edit

Read the tab mode together with the page’s own constraints. Here is how Draft decides whether to offer editing.

<!-- quote: packages/maxitor-plugin-template/web/app/[org]/items/[item_id]/DraftView.tsx -->
```tsx
  const query = usePanelQuery();
  const { at, paint } = query;
  const locked = useTabReadOnly();
  const now = !locked && !at && other === null;
```

Take the headers from the current tab at the time of the request. The gateway carries that context in the plugin’s signed token.

<!-- quote: packages/maxitor-plugin-template/web/app/[org]/notes/api.ts -->
```ts
    const answer = await fetch(`/p/notes/api/${encodeURIComponent(org)}${path}`, {
      method,
      headers: { ...tabWriteHeaders(), ...(body === undefined ? {} : { "content-type": "application/json" }) },
      body: body === undefined ? undefined : JSON.stringify(body),
      credentials: "same-origin",
    });
```

The backend verifies the token and its organization before asking the core for a current write decision. Notes uses this coordinator on every mutation, including publication and rollback. Continue checking membership, item access and conflicts even when the core allows the write.

<!-- quote: packages/maxitor-plugin-template/src/maxitor_notes/organization_auth_coordinator.py -->
```python
        if self._guard:
            reason = await self._guard.refusal(bearer, organization)
            if reason:
                raise NotesRefusalError(reason, 403)
```

Call `useFollowEditor` for a dirty editor. A failed save leaves the user in the editor. Register `usePrivateDraft` with a record-specific key before declaring `draftRecovery`. Recovery belongs to the original tab.

## Show a local save notice

In a client component under `PanelDocument`, import `useNotify` from `@maxitor/panel` and call `const notify = useNotify()` at the top of the component. In the save handler, call `if (await save()) notify("Draft saved")` after the usual edit checks. The [complete button example](../core-api.md#notifications) also disables the action during Follow and when viewing history.

Save twice in Anna’s tab. Anna sees one **Draft saved** card from Notes until she dismisses it. Boris sees neither the notice nor the saved private draft. Keep secrets and draft content out of the message. Try the [two-session check](13-tests.md) with the same button.

## Tell the core which records can travel

Declare support once for the installed backend after its writes and editors are guarded. These are the routes used by Notes.

<!-- quote: packages/maxitor-plugin-template/src/maxitor_notes/app.py -->
```python
    writes = OrganizationAuthCoordinator(tokens, FollowGuard(keys, passport["id"]))
    prefix = f"/p/{passport['name']}/api/{{organization}}"
    adapter.post(f"{prefix}{INVITATION_RECEIVER}", InvitationAcceptedAction, connections=connections,
                 auth_coordinator=ReceiverAuthCoordinator.for_plugin(passport["id"], INVITATION_RECEIVER, keys))
    adapter.get(f"{prefix}/follow-anchor", ReadFollowAnchorAction, connections=connections)
    adapter.get(f"{prefix}/follow-contract", FollowContractAction)
    adapter.post(f"{prefix}/items", AddItemAction, connections=connections, auth_coordinator=writes)
```

`follow-contract` reports version 1. `follow-anchor` checks whether each person can read this record on this page at the requested moment. A page may be readable even when one of its records is private. Resolve a permitted card from the viewer’s own data with `PanelPage.readCard`. Without a positive record decision the core withholds the anchored pointer, selection and card.

See the [request and response formats](../core-api.md#follow-support-and-record-access) and [who owns each decision](../responsibilities.md). Continue to [13. Tests](13-tests.md).
