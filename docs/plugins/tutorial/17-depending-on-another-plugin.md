# 17. Depending on another plugin

[Tests](13-tests.md) · [Tutorial index](index.md) · [Core API](../core-api.md)

A task plugin needs to show the current title of a Notes item when the user opens a task. It can ask Notes for the current value. The plugin also wants to update its own search index after every rename. A subscription delivers those changes in order while the task plugin is available and retains eligible deliveries while its process is offline.

## Declare the dependency

The [observer fixture](../../../packages/maxitor/maxitor-core/tests/events_host/fixtures/notes_observer/app.py) uses these entries in a format 5 passport. Choose the verified writer range for your plugin. Here Notes must already be installed and enabled in the same organization.

<!-- quote: packages/maxitor/maxitor-core/tests/events_host/fixtures/notes_observer/maxitor-plugin.yaml -->
```yaml
dependencies:
  - extension: events
    version: ">=1.0,<2"
  - id: io.github.bystrovmaxim.notes
    version: ">=0.19,<1"
    source: {pip: maxitor-plugin-template}
events:
  receives:
    - from: io.github.bystrovmaxim.notes
      events: [ItemAddedEvent]
      channels: [business]
      levels: [info]
      receiver: /events/item-added
    - from: io.github.bystrovmaxim.notes
      events: [ItemRenamedEvent]
      channels: [business]
      levels: [info]
      receiver: /events/item-renamed
```

## Read as the current member

Inside a backend resource, use `POST /api/v1/gateway/exchange` to exchange the current user's gateway token for a token addressed to Notes. This example assumes an authenticated Atlas request, a verified organization code and an HTTP client with a timeout. It calls `GET /p/notes/api/atlas/lists/list_items` for the first page.

```python
import os

async def first_page(client, member_token, organization):
    gateway = os.environ["MAXITOR_GATEWAY_URL"].rstrip("/")
    exchange = await client.post(
        gateway + "/api/v1/gateway/exchange",
        json=dict(token=member_token, plugin="notes", organization=organization, kind="backend", write=False),
    )
    exchange.raise_for_status()
    target = exchange.json()
    page = await client.get(
        target["address"].rstrip("/") + f"/p/notes/api/{organization}/lists/list_items",
        headers={"Authorization": "Bearer " + target["token"]},
        params={"limit": 50},
    )
    page.raise_for_status()
    return page.json()
```

[ExchangeTokenAction](../../../packages/maxitor/maxitor-core/maxitor/core/plugins/actions/exchange_token_action.py) preserves the subject, organization and roles. [ListItemsAction](../../../packages/maxitor-plugin-template/src/maxitor_notes/actions/list_items_action.py) checks the member and returns `entries` and `next`. Pass a returned cursor as `after` for another page. Handle an unavailable dependency and never fall back to reading its tables. An undeclared or disabled dependency returns 404. A foreign organization returns 401. A write requires `write: true` and the current tab's permission.

## Receive a change

The observer accepts `ItemRenamedEvent` on `/events/item-renamed`. `ObserveRenamedAction` receives the item id and both titles. Use those supplied values, even if the user has renamed the item again. Do not call Notes with a worker token. See [matching and version changes](../../extensions/events/plugins.md#choose-the-recipients) for the optional `revision` field and wildcard behavior.

For a stateful effect, follow the [Notes subscription to the core](../../../packages/maxitor-plugin-template/src/maxitor_notes/maxitor-plugin.yaml). Its `InvitationAcceptedAction` checks the route and organization before invoking the SDK helper.

<!-- quote: packages/maxitor-plugin-template/src/maxitor_notes/actions/invitation_accepted_action.py -->
```py
        if ctx.get("user.receiver") != INVITATION_RECEIVER or params.fields.organization_id != ctx.get(
            "user.organization_id"
        ):
            raise AccessDenied(FORBIDDEN_OBJECT)
        organization = UUID(params.fields.organization_id)
        storage = cast(NotesStorage, connections[NOTES_CONNECTION_KEY])
        return await receive(storage, organization, params, lambda: storage.count_invitation(organization))
```

The resource increments the count without committing on its own. The SDK commits that change with the receipt on the same connection. A retry returns the same id and `received: true`. This is the assertion in the [receiver test](13-tests.md#event-receivers).

<!-- quote: packages/maxitor-plugin-template/tests/test_invitation_receiver.py -->
```py
        for row, expected in [(a, 1), (a, 1), (b, 2), (a, 2)]:
            reply = deliver(row)
            assert reply.status_code == 200, reply.text
            assert reply.json() == {"id": row["id"], "received": True}
            assert count(ATLAS) == expected and count(BIRCH) == 0
```

To inspect all submitted plugin fields as an administrator, install [Event Log](../../extensions/events/journal.md) and approve the organization scope separately. An ordinary wildcard never grants that access.
