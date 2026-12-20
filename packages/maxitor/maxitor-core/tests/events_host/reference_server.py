"""Loopback-only HTTP listeners for the pinned runner and the installed registry."""

import asyncio
import secrets
import socket
import threading
from contextlib import asynccontextmanager, nullcontext

import uvicorn
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from maxitor.core.plugins.plugin_tokens import PLUGIN_TOKENS_CONNECTION_KEY, PluginTokensController
from maxitor.core.plugins.storage.plugin_registry_storage import REGISTRY, PluginRegistryStorage
from maxitor.core.plugins.storage.plugins_storage import PLUGINS_CONNECTION_KEY, PluginsStorage
from maxitor.core.presence.registry import PRESENCE_CONNECTION_KEY, PresenceRegistryController
from maxitor.core.server import create_app
from maxitor.core.settings import CoreSettings
from maxitor.core.storage.core_storage import CORE_CONNECTION_KEY, CoreStorage
from maxitor.core.storage.reference_operator_storage import REFERENCE_OPERATORS, ReferenceOperatorStorage
from maxitor.core.tokens import SessionTokensController
from maxitor_plugin_sdk.extensions.lock import read_lock

from aoa.action_machine.graph.node_graph_coordinator_factory import create_node_graph_coordinator
from aoa.action_machine.resources.per_call_connection import PerCallConnection
from aoa.action_machine.resources.postgres import PostgresPool
from aoa.action_machine.runtime.action_product_machine import ActionProductMachine

from .installation import docker, owned, verify


def selection(host):
    """Follow the activated host's public lock without copying credentials into the test database."""
    root = host.runtime.resolve()
    link = root / "current"
    if not link.is_symlink():
        container = verify(owned(host.root), "app")
        raw = docker("exec", container, "cat", "/stand/deployment/current/extensions.lock").encode()
        lock = read_lock(raw)
        assert [entry.id for entry in lock.extensions] == ["events"]
        folder = root / "releases" / lock.generation / "extensions"
        folder.mkdir(parents=True)
        (folder / "extensions.lock").write_bytes(raw)
        link.symlink_to(folder.relative_to(root))
    return link


def machine():
    return ActionProductMachine(graph_coordinator=create_node_graph_coordinator())


@asynccontextmanager
async def listener(app, *, background=False):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        sock.listen()
        sock.setblocking(False)
        config = uvicorn.Config(app, host="127.0.0.1", lifespan="on" if background else "off",
                                access_log=False, log_config=None, log_level="error", timeout_graceful_shutdown=4)
        server = uvicorn.Server(config)
        server.capture_signals = nullcontext
        if background:
            task = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
            task.start()
        else:
            worker = asyncio.create_task(server.serve(sockets=[sock]))
        try:
            async with asyncio.timeout(15):
                while not server.started:
                    if server.should_exit:
                        raise RuntimeError("The isolated participant could not start")
                    await asyncio.sleep(0.01)
            yield "http://127.0.0.1:" + str(sock.getsockname()[1])
        finally:
            server.should_exit = True
            if background:
                await asyncio.to_thread(task.join, 12)
                assert not task.is_alive()
            else:
                await worker


class Core:
    """Serve the production actions on a private socket. Only the writer and delivery loop stay offline."""

    def __init__(self, host):
        self.host = host
        self.presence = PresenceRegistryController()
        self.keys = PluginTokensController(Ed25519PrivateKey.generate())
        self.secret = secrets.token_urlsafe(48)
        self.sessions = SessionTokensController(self.secret)
        self.org = str(host.organization_id)

    def app(self):
        pool = {}

        async def close(store):
            await store.close()

        current = selection(self.host)

        def connect(kind):
            args = {} if kind is CoreStorage else {"selection_link": current}
            return PerCallConnection(factory=lambda: kind(pool=pool["db"], **args), finalize=close)

        policy = ",".join(f"{self.org}/{self.host.accounts['admin']}/{action}" for action in ("inspect", "retry", "repair"))
        core = create_app(
            CoreSettings(session_secret=self.secret),
            resources={
                REGISTRY: connect(PluginRegistryStorage), PLUGINS_CONNECTION_KEY: connect(PluginsStorage),
                CORE_CONNECTION_KEY: connect(CoreStorage), REFERENCE_OPERATORS: ReferenceOperatorStorage(policy),
                PLUGIN_TOKENS_CONNECTION_KEY: self.keys, PRESENCE_CONNECTION_KEY: self.presence,
            },
            machine=machine(),
        )
        original = core.router.lifespan_context

        @asynccontextmanager
        async def lifespan(app):
            async with PostgresPool(self.host.registry_dsn, min_size=1, max_size=8) as db:
                pool["db"] = db
                async with original(app):
                    yield

        core.router.lifespan_context = lifespan
        return core
