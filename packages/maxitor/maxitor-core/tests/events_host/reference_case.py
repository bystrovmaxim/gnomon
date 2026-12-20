"""Drive packaged consumers through signed member and service requests against the live registry."""

import importlib
import os
import sys
from contextlib import AsyncExitStack
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

import httpx
from maxitor.core.plugins.delegation_guard import DelegationGuard
from maxitor.core.tokens import SESSION_COOKIE

from .reference_controls import ReferenceControls
from .reference_proxy import ReferenceProxy
from .reference_server import Core, listener, machine


def checked(response):
    if not response.is_success:
        raise AssertionError((response.request.url.path, response.status_code, response.text[:500]))
    return response.json()


class ReferenceCase:
    def __init__(self, root, host, *, owner_only=False):
        self.owner_only = owner_only
        self.root, self.host = root, host
        self.code = host.organization_code
        self.organization_id = host.organization_id
        self.db, self.installations, self.releases = host.db, host.installations, host.releases
        self.core = Core(host)
        self.proxy = ReferenceProxy(self)
        self.stack = AsyncExitStack()
        self.participants = {}
        self.apps = {}
        self.faults = {}
        self.headers = {}
        self.addresses = {}
        self.item_bodies = {}
        self.notes_wheel = Path((root / "references/notes-wheel-path").read_text().strip())
        self.notes_dir = root / "plugins/maxitor_notes"

    async def __aenter__(self):
        try:
            self.origin = await self.stack.enter_async_context(listener(self.core.app(), background=True))
            self.client = await self.stack.enter_async_context(httpx.AsyncClient(trust_env=False, timeout=25))
            self.stack.enter_context(patch.object(sys, "path", [str(self.root / "plugins"), *sys.path]))
            await self.actor_headers()
            for name in (("notes",) if self.owner_only else self.installations):
                await self.start(name)
            return self
        except BaseException:
            await self.stack.aclose()
            raise

    async def __aexit__(self, *_exc):
        await self.stack.aclose()

    async def actor_headers(self):
        for actor, account in self.host.accounts.items():
            session = str(uuid4())
            token = self.core.sessions.session(str(account), datetime.now(UTC), session)
            tab = self.core.presence.issue(str(self.organization_id), str(account), session)
            self.headers[actor] = {"cookie": f"{SESSION_COOKIE}={token}", "x-maxitor-tab": tab, "x-maxitor-tab-revision": "0"}

    async def start(self, name):
        assert name in self.installations and name not in self.participants
        stack = await self.stack.enter_async_context(AsyncExitStack())
        self.participants[name] = stack
        module_name = "maxitor_notes.app" if name == "notes" else name + ".app"
        module = importlib.import_module(module_name)
        if not Path(module.__file__).resolve().is_relative_to(self.root.resolve()):
            raise ValueError(f"{name} came from outside the reviewed stand")
        inputs = dict(dsn=self.host.dsn[name], jwks_url=self.origin + "/api/v1/jwks", machine=machine())
        if name != "notes":
            self.faults[name] = ReferenceControls(name, self.installations[name], self.releases[name], self.proxy)
            inputs.update(
                gateway_origin=self.origin, service_key=self.host.secrets[name], transport=self.faults[name], recovery=False,
            )
        with patch.dict(os.environ, MAXITOR_REVIEWED_RELEASE=str(self.releases[name])):
            app = module.create_app(**inputs)
        self.apps[name] = app
        await stack.enter_async_context(app.router.lifespan_context(app))
        guarded = DelegationGuard(app, name, str(self.releases[name]), self.origin)
        address = await stack.enter_async_context(listener(guarded))
        changed = await self.host.admin.execute(
            "UPDATE plugin_process SET address=$1 WHERE plugin_version_id=$2 AND kind='backend'",
            address, self.releases[name],
        )
        assert changed == "UPDATE 1"
        self.addresses[name] = address

    async def restart(self, name):
        await self.participants.pop(name).aclose()
        await self.start(name)

    async def tick(self, name, retry=False):
        return await self.apps[name].state.references.recovery.run_once(retry=retry)

    async def drain(self, *names):
        for _ in range(16):
            if not sum([await self.tick(name) for name in names]):
                return
        raise AssertionError("The isolated recovery batch did not settle")

    async def core_request(self, method, path, *, actor="admin", **kwargs):
        return await self.client.request(method, self.origin + path, headers=self.headers[actor], **kwargs)

    async def operator(self, path, *, method="GET", actor="admin", **fields):
        values = {"installation": str(self.installations["notes"]), **fields}
        args = {"params": {"organization": self.code, **values}} if method == "GET" else {"json": {"code": self.code, **values}}
        return await self.core_request(method, "/api/v1/plugins/references/" + path, actor=actor, **args)

    async def request(self, name, method, path, *, json=None, actor="admin"):
        assert path.startswith("/") and not path.startswith("//")
        tab = self.headers[actor]
        reply = await self.core_request("POST", "/api/v1/gateway/pass", actor=actor, json={
            "plugin": name, "organization": self.code, "kind": "backend", "method": method,
            "tab": tab["x-maxitor-tab"], "tab_revision": int(tab["x-maxitor-tab-revision"]),
        })
        if not reply.is_success:
            return reply
        grant = reply.json()
        assert grant["address"] == self.addresses[name]
        return await self.client.request(
            method, f"{grant['address']}/p/{name}/api/{self.code}{path}", json=json,
            headers={"authorization": "Bearer " + grant["token"]},
        )

    async def create(self, name, key="42"):
        return checked(await self.request(name, "POST", "/items", json={"key": key, "title": f"Review {key}", "text": "Plan"}))

    async def item(self, name, key="42"):
        rows = checked(await self.request(name, "GET", "/items"))["items"]
        return next(row for row in rows if row["source"]["key"] == key)

    def edit_request(self, item, target, index=0):
        slot = item["slots"][index]
        return {
            "source": item["source"], "relation": slot["relation"], "slot": slot["slot"], "operation_id": str(uuid4()),
            "target": target, "owner": slot["owner"],
        }

    async def attach(self, name, item, target, index=0):
        body = self.edit_request(item, target, index)
        result = checked(await self.request(name, "POST", "/references/attach", json=body))
        assert result["outcome"] == "saved", result
        return result

    async def detach(self, name, item, index=0):
        slot = item["slots"][index]
        data = {"source": item["source"], "relation": slot["relation"], "slot": slot["slot"], "operation_id": str(uuid4())}
        return checked(await self.request(name, "POST", "/references/detach", json=data))

    async def new_item(self):
        result = checked(await self.request("notes", "POST", "/items", json={"title": "Issue " + uuid4().hex}))
        self.item_id = result["item_id"]
        return self.item_id

    async def add(self, item):
        text = "Published " + uuid4().hex
        checked(await self.request("notes", "POST", "/notes", json={"item_id": item, "body": text}))
        key = str(await self.db["notes"].fetchval(
            "SELECT note_id FROM note_change WHERE organization_id=$1 AND body=$2", self.organization_id, text,
        ))
        self.item_bodies[key] = text
        return key

    async def resolve(self, key):
        lifetime = await self.db["notes"].fetchval(
            "SELECT id FROM reference_targets WHERE organization_id=$1 AND target_key=$2 AND closed_at IS NULL",
            self.organization_id, key,
        )
        assert lifetime
        return {"type": "note", "key": key, "lifetime": str(lifetime)}

    async def note(self):
        item = await self.new_item()
        key = await self.add(item)
        assert (await self.publish(item))["number"] == 1
        return await self.resolve(key)

    async def edit(self, item, note, text, base, *, actor="admin"):
        return checked(await self.request("notes", "PATCH", "/notes", actor=actor, json={
            "item_id": item, "note_id": note["key"], "body": text,
            "base_body": self.item_bodies[note["key"]], "base_revision": base,
        }))

    async def delete(self, item, note, base):
        return checked(await self.request("notes", "DELETE", f"/notes/{note['key']}?item_id={item}&base_revision={base}"))

    async def publication(self, item, *, actor="admin", **choices):
        return await self.request("notes", "POST", "/revisions", actor=actor, json={
            "item_id": item, "title": "Launch", "comment": "Reviewed", **choices,
        })

    async def publish(self, item, **options):
        return checked(await self.publication(item, **options))

    async def rollback(self, item, number):
        return await self.request("notes", "POST", "/revisions/rollback", json={
            "item_id": item, "to_revision": number, "title": "Earlier plan", "comment": "Restore draft base",
        })

    async def active(self, name, enabled):
        operation = "enable" if enabled else "disable"
        data = {"code": self.code, "passport_id": self.host.passports[name]}
        plan = checked(await self.core_request("POST", "/api/v1/plugins/preview", json={**data, "operation": operation}))
        checked(await self.core_request("POST", f"/api/v1/plugins/{operation}", json={**data, "review": plan["review"]}))
        await self.actor_headers()

    async def check_tenants(self, original, target):
        second = self.host.for_other()
        prior = self.host, self.headers, self.code, self.organization_id
        try:
            self.host, self.code, self.organization_id = second, second.organization_code, second.organization_id
            self.headers = {}
            await self.actor_headers()
            name = "reference_tasks"
            same_key = await self.create(name, original["source"]["key"])
            assert same_key["source"]["lifetime"] != original["source"]["lifetime"]
            response = await self.request(name, "POST", "/references/attach", json=self.edit_request(same_key, target))
            assert not response.is_success or response.json()["outcome"] != "saved"
        finally:
            self.host, self.headers, self.code, self.organization_id = prior
