# 6. The backend

**Builds on**: [5. Writing](05-writing.md). **Next**: [7. A place in the tree](07-a-place-in-the-tree.md).

`app.py` is the passport's `backend.app`: every route is an action under `/p/<name>/api/{organization}`, and every request comes through Maxitor's gateway with a token the core issued for this plugin alone.

<!-- quote: packages/maxitor-plugin-template/src/maxitor_notes/app.py -->
```python
    tokens = JwtAuthCoordinator(
        jwks_url=keys,
        algorithm="EdDSA",
        audience=passport["id"],
        issuer="maxitor",
        role_registry=CORE_ROLES,
        session_id_claim="sid",
    )
    adapter = FastApiAdapter(
        machine=writer.machine,
        auth_coordinator=OrganizationAuthCoordinator(tokens),
        title=passport["title"],
        version=passport["version"],
    )
    writes = OrganizationAuthCoordinator(tokens, FollowGuard(keys, passport["id"]))
    prefix = f"/p/{passport['name']}/api/{{organization}}"
```

- The token is signed with `EdDSA` by the core's key and checked by the core's JWKS (`MAXITOR_CORE_JWKS_URL`); a token for another plugin, another key or older than 60 seconds is refused.
- The plugin never sees the person's session: the gateway removes the core's cookies.
- The coordinator checks the organization in the signed token against the route. Notes uses `auth_coordinator=writes` on member writes. The SDK asks the core whether the person's tab can still write. A following tab receives HTTP 403.

The [coordinator](../../../packages/maxitor-plugin-template/src/maxitor_notes/organization_auth_coordinator.py) retains the signed `organization_id`, `installation_id`, `release` and `enabled_since` together in `user.installation`. [The write check](05-writing.md#adding-a-note) compares that original authority with the current installation inside the transaction. An old request can still have a valid signature after removal. Never supply these fields from a browser form or substitute the latest installation.

## The core's roles

A plugin has no roles of its own. The token carries the person's role in the core in that organization — `member` for every active user, `administrator` for its administrators — and `service` for the plugin's own call with no person. Actions check them with the SDK's classes:

```python
from maxitor_plugin_sdk.roles import MemberRole

@check_roles(MemberRole)
```

A missing role is answered 403; another organization's object 404, as if it did not exist:

<!-- quote: packages/maxitor-plugin-template/src/maxitor_notes/app.py -->
```python
    @app.exception_handler(AccessDenied)
    async def denied(_request: Request, error: AccessDenied) -> JSONResponse:
        """A role the token lacks is 403; another organization's object is 404, as if it did not exist."""
        if error.verdict.gate == Gate.ACCESS_DECIDE:
            return JSONResponse(status_code=404, content={"error": "not_found"})
        return JSONResponse(status_code=403, content={"error": "forbidden"})
```

Notes uses the SDK's [EventMachine](../../extensions/events/index.md#send-an-event-from-a-plugin) for its adapter. The [worker POST](../../../packages/maxitor-plugin-template/src/maxitor_notes/actions/invitation_accepted_action.py) has a dedicated delivery coordinator. An administrator's browser token cannot call it. Worker credentials confer no page access.

## Check it

On the local stand, signed in as a member: the reading of chapter 4 answers `200`. Signed out: `401`. With another organization's code: `404`. Maxitor's runner keeps the backend running in its container: for Notes 0.23.1, `docker kill maxitor-notes_0_23_1-backend`, and within a round it answers again. Use the container name of the version installed on your stand.
