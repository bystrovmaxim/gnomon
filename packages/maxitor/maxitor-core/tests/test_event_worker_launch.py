"""Exercise worker readiness, ledger checks and shutdown without web secrets or migrations."""

import asyncio
import hashlib
import json
import secrets
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest
from maxitor.core import launch
from maxitor.core.extensions import event_worker
from maxitor.core.extensions.registered_socket import registered_sockets
from maxitor.core.extensions.settings_file import PASSWORD
from maxitor_plugin_sdk.events import machine
from maxitor_plugin_sdk.events.intake_client import IntakeClient

from tests.events_host.fixtures import database as database
from tests.events_host.fixtures import install, observer, offered, publish, service, subscribe
from tests.events_host.fixtures import packaged as packaged
from tests.events_host.supervisor import supervise


def test_worker_refuses_an_unselected_release(monkeypatch, capsys):
    monkeypatch.delenv("MAXITOR_EXTENSIONS_DIR", raising=False)
    monkeypatch.delenv("_MAXITOR_PINNED_GENERATION", raising=False)
    with pytest.raises(SystemExit):
        launch.main(["worker", "events"])
    assert "needs a selected deployment" in capsys.readouterr().err


async def test_supervisor_restarts_without_privileged_process_settings(tmp_path):
    entry = tmp_path / "worker"
    record = tmp_path / "calls"
    entry.write_text(f"""#!/bin/sh
test -z "$MAXITOR_CORE_DSN$MAXITOR_GATEWAY_KEY_FILE$MAXITOR_INSTALLER_DSN" || exit 3
echo "$@" >> '{record}'
""")
    entry.chmod(0o700)
    stop = asyncio.Event()
    env = dict.fromkeys(
        (
            "MAXITOR_CORE_DSN",
            "MAXITOR_GATEWAY_KEY_FILE",
            "MAXITOR_INSTALLER_DSN",
            "MAXITOR_EXTENSIONS_DIR",
            "MAXITOR_EVENTS_WORKER_KEY_FILE",
            "MAXITOR_EVENTS_CORE_URL",
            "MAXITOR_EVENTS_DATABASE_URL",
        ),
        "configured",
    )
    job = asyncio.create_task(supervise(str(entry), env, stop))
    try:
        async with asyncio.timeout(5):
            while not record.exists() or len(record.read_text().splitlines()) < 2:
                await asyncio.sleep(0.01)
    finally:
        stop.set()
        await job
    assert record.read_text().splitlines() == ["worker events"] * 2


async def test_worker_stops_and_releases_head_on_generation_change(database, monkeypatch, tmp_path):
    resources = {}
    key = secrets.token_hex(24)
    secret = tmp_path / "worker.key"
    secret.write_text(key)
    secret.chmod(0o600)
    dsn = database["ext_events"]
    password = dsn.split("@")[0].rsplit(":", 1)[1]
    monkeypatch.setenv("MAXITOR_EVENTS_WORKER_KEY_FILE", str(secret))
    monkeypatch.setenv("MAXITOR_EVENTS_DATABASE_URL", "postgresql://" + dsn.split("@")[1])
    db = await observer(database)
    dispatched = asyncio.Event()
    outdated = asyncio.Event()

    async def backend(reader, writer):
        try:
            head = await reader.readuntil(b"\r\n\r\n")
            length = next(
                line.split(b":")[1] for line in head.lower().splitlines() if line.startswith(b"content-length:")
            )
            event = json.loads(await reader.readexactly(int(length)))
            if event["position"] == 1:
                dispatched.set()
            await reader.read()
        finally:
            writer.close()

    def recheck():
        if outdated.is_set():
            raise ValueError("generation changed")

    try:
        await publish(db, "PauseEvent")
        _, version = await install(db, "io.test.paused")
        await subscribe(db, version, "PauseEvent")
        async with service(database) as client:
            assert (await client.submit([offered("PauseEvent")])).status_code == 200
        server = await asyncio.start_server(backend, "127.0.0.1", 0)
        port = server.sockets[0].getsockname()[1]
        await db.execute(
            "INSERT INTO plugin_process VALUES ($1,$2,'backend',$3)", uuid4(), version, f"http://127.0.0.1:{port}"
        )
        async with (
            server,
            service(
                database,
                service_key=key,
                credentials={"worker": hashlib.sha256(key.encode()).hexdigest()},
                resources=resources,
            ) as client,
        ):
            candidate = resources["candidate"]
            selection = SimpleNamespace(
                lock=lambda: SimpleNamespace(extensions=[candidate.entry]),
                recheck=recheck,
                generation="a" * 32,
                site=database["package"].parent,
            )
            monkeypatch.setattr(
                event_worker.ExtensionRuntime, "build", lambda *_: (resources["target"], registered_sockets())
            )
            monkeypatch.setattr(
                event_worker,
                "_review",
                lambda *_: replace(candidate, settings={**candidate.settings, PASSWORD: password}),
            )
            monkeypatch.setattr(
                event_worker,
                "IntakeClient",
                lambda *args: IntakeClient("http://core", key, transport=client._http._transport),
            )
            original = event_worker._history

            async def missing_step(*args):
                return replace(await original(*args), completed=0)

            with monkeypatch.context() as mismatch:
                mismatch.setattr(event_worker, "_history", missing_step)
                with pytest.raises(ValueError, match="ledger"):
                    await event_worker.run_worker(selection)
            assert not dispatched.is_set()
            build_graph = Mock(wraps=machine.create_node_graph_coordinator)
            monkeypatch.setattr(machine, "create_node_graph_coordinator", build_graph)
            job = asyncio.create_task(event_worker.run_worker(selection))
            try:
                async with asyncio.timeout(5):
                    while not dispatched.is_set():
                        if job.done():
                            await job
                        await asyncio.sleep(0.01)
                outdated.set()
                with pytest.raises(ExceptionGroup) as failure:
                    await asyncio.wait_for(job, 3)
                assert any("generation changed" in str(error) for error in failure.value.exceptions)
            finally:
                job.cancel()
                await asyncio.gather(job, return_exceptions=True)
            build_graph.assert_called_once_with()
            assert await db.fetchval("SELECT acknowledged_mark FROM event_queue_heads FOR UPDATE NOWAIT") == 1
            assert not await db.fetchval("SELECT count(*) FROM event_deliveries WHERE resolved_at IS NOT NULL")
    finally:
        await db.close()
