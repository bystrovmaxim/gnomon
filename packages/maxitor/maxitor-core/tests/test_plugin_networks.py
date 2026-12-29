# packages/maxitor/maxitor-core/tests/test_plugin_networks.py
"""
A plugin version's Docker network goes with the version: Docker gives a host about thirty networks, and one left
behind by every version stopped once used them up so that no plugin could start.
"""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from maxitor.core.plugins.plugin_processes import RUNNER_LABEL, VERSION_LABEL, Plan, PluginProcessesController
from maxitor.core.plugins.storage.plugin_runtime_storage import PluginRuntimeStorage
from maxitor.core.plugins.storage.wheel_storage import WheelStorage


def _docker_answering(monkeypatch: pytest.MonkeyPatch, answers: dict[tuple[str, ...], tuple[int, str]]) -> list[tuple[str, ...]]:
    """Docker pretended: each call is recorded; one beginning with a key of ``answers`` gets its answer, any other succeeds."""
    calls: list[tuple[str, ...]] = []

    async def docker(*args: str) -> tuple[int, str]:
        calls.append(args)
        return next((answer for start, answer in answers.items() if args[: len(start)] == start), (0, ""))

    monkeypatch.setattr("maxitor.core.plugins.plugin_processes.docker", docker)
    return calls


def _runner_with_database() -> PluginProcessesController:
    return PluginProcessesController(
        PluginRuntimeStorage(Path("/nowhere"), "postgresql://u@db/maxitor"), WheelStorage(Path("/nowhere")),
        gateway_url="http://host.docker.internal:3010", db_container="stand-pg", runner="second",
    )


async def test_a_stopped_version_takes_its_network_with_it_so_dockers_networks_never_run_out(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = _docker_answering(monkeypatch, {("network", "ls"): (0, "maxitor-second-notes_0_15_7")})
    await _runner_with_database().stop("v7")
    listed = next(call for call in calls if call[:2] == ("network", "ls"))
    assert f"label={VERSION_LABEL}=v7" in listed and f"label={RUNNER_LABEL}=second" in listed
    # The database's container is let go first: while it is joined, Docker counts the network as in use.
    assert calls[-2:] == [("network", "disconnect", "--force", "maxitor-second-notes_0_15_7", "stand-pg"), ("network", "rm", "maxitor-second-notes_0_15_7")]


async def test_a_version_whose_containers_are_gone_but_whose_network_is_left_is_still_seen_so_the_round_stops_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _docker_answering(monkeypatch, {("ps",): (0, "v6"), ("network", "ls"): (0, "v6\nv7")})
    assert await _runner_with_database().running_versions() == {"v6", "v7"}


async def test_a_runner_starting_afresh_removes_every_network_of_its_own(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = _docker_answering(monkeypatch, {("network", "ls"): (0, "maxitor-second-notes_0_15_6\nmaxitor-second-notes_0_15_7")})
    await _runner_with_database().stop_all()
    listed = next(call for call in calls if call[:2] == ("network", "ls"))
    assert f"label={VERSION_LABEL}" in listed and f"label={RUNNER_LABEL}=second" in listed
    assert [call[-1] for call in calls if call[:2] == ("network", "rm")] == ["maxitor-second-notes_0_15_6", "maxitor-second-notes_0_15_7"]


async def test_a_versions_network_is_labelled_with_it_and_its_runner(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = _docker_answering(monkeypatch, {("network", "inspect"): (1, "No such network")})
    processes = _runner_with_database()
    monkeypatch.setattr(processes._runtime, "env_path", lambda schema: Path("/nowhere") / schema / ".env")
    monkeypatch.setattr("maxitor.core.plugins.plugin_processes.read_env_file", lambda path: {})
    processes._backends["image"] = ("a" * 64, Plan("notes:app", None))
    with pytest.raises(RuntimeError, match="not_published"):
        await processes.start("v7", "backend", "notes_0_15_7", "image")
    created = next(call for call in calls if call[:2] == ("network", "create"))
    assert created == ("network", "create", "--label", f"{VERSION_LABEL}=v7", "--label", f"{RUNNER_LABEL}=second", "maxitor-second-notes_0_15_7")


async def test_a_network_docker_cannot_make_stops_the_start_in_dockers_own_words(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = _docker_answering(monkeypatch, {
        ("network", "inspect"): (1, "No such network"),
        ("network", "create"): (1, "Error response from daemon: all predefined address pools have been fully subnetted"),
    })
    with pytest.raises(RuntimeError, match=r"the network maxitor-second-notes_0_15_7 could not be made: .*address pools have been fully subnetted"):
        await _runner_with_database().start("v7", "backend", "notes_0_15_7", "image")
    assert not any(call[0] == "run" for call in calls)


async def test_backend_rechecks_direct_and_delegated_callers_before_dispatch(monkeypatch):
    import httpx
    from maxitor.core.plugins.delegation_guard import DelegationGuard

    from tests import optional_fixture as f

    w = f.pair()
    original = f.issued(w, "catalog")
    delegated = f.exchange(w, f.issued(w)).json()["token"]
    calls = []

    async def app(scope, receive, send):
        calls.append("app")
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b""})

    def verify(self, credential, data):
        calls.append("verify")
        if unavailable:
            raise OSError("unreachable")
        return w.client.post(f.BASE + "delegation/check", json=data, headers={"authorization": credential}).status_code

    unavailable = False
    monkeypatch.setattr(DelegationGuard, "verify", verify)
    guard = DelegationGuard(app, "catalog", f.selected(w, "catalog")["plugin_version_id"], "http://core")
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=guard), base_url="http://backend") as client:
        for bearer in (original, delegated):
            response = await client.get(
                "/p/catalog/api/atlas/items?id=7", headers={"Authorization": "Bearer " + bearer}
            )
            assert response.is_success
        assert calls == ["verify", "app", "verify", "app"]
        row = f.selected(w, "catalog")
        row["state"] = "removing"
        assert (await client.get("/p/catalog/api/atlas/items", headers={"Authorization": "Bearer " + original})).status_code == 404
        row["state"] = "enabled"
        headers = {"Authorization": "Bearer " + delegated}
        assert (await client.get("/p/catalog/api/atlas/items?id=8", headers=headers)).status_code in (401, 404)
        import base64
        import json

        legacy = base64.urlsafe_b64encode(
            json.dumps({"iss": "maxitor", "org": "atlas", "sub": "account"}).encode()
        ).decode()
        assert (
            await client.get("/p/catalog/api/atlas/items", headers={"Authorization": "Bearer e30." + legacy + ".old"})
        ).status_code == 401
        assert (
            await client.get(
                "/p/catalog/api/atlas/items",
                headers=[("authorization", "Bearer " + original), ("authorization", "Bearer " + delegated)],
            )
        ).status_code == 401
        unavailable = True
        assert (await client.get("/p/catalog/api/atlas/items?id=7", headers=headers)).status_code == 502
        assert calls.count("app") == 2


def test_format_six_image_checks_distribution_contents_even_for_an_unrelated_name(tmp_path):
    from importlib.metadata import distributions

    from maxitor.core.plugins.delegation_guard import check_image

    for name, filename in (("main", "board/maxitor-plugin.yaml"), ("ordinary", "lib/runtime.py")):
        target = tmp_path / filename
        target.parent.mkdir()
        target.touch()
        info = tmp_path / (name + "-1.dist-info")
        info.mkdir()
        (info / "METADATA").write_text("Name: " + name + "\nVersion: 1\n")
        (info / "RECORD").write_text(filename + ",,\n")
    check_image(distributions(path=[str(tmp_path)]))
    (tmp_path / "innocent").mkdir()
    (tmp_path / "innocent/maxitor-plugin.yaml").touch()
    (info / "RECORD").write_text("innocent/maxitor-plugin.yaml,,\n")
    with pytest.raises(ValueError):
        check_image(distributions(path=[str(tmp_path)]))


@pytest.mark.skipif(shutil.which("docker") is None, reason="needs Docker on the host")
async def test_format_six_checks_the_installed_distributions_before_starting_the_image(tmp_path):
    import sys
    import zipfile
    from uuid import uuid4

    from maxitor.core.plugins import delegation_guard
    from maxitor.core.plugins.plugin_processes import EnvironmentInstallError, docker

    def wheel(name, entry):
        folder = name + "-2.0.0.dist-info/"
        with zipfile.ZipFile(tmp_path / (name + "-2.0.0-py3-none-any.whl"), "w") as archive:
            archive.writestr(
                folder + "METADATA", f"Metadata-Version: 2.1\nName: {name.replace('_', '-')}\nVersion: 2.0.0\n"
            )
            archive.writestr(folder + "WHEEL", "Wheel-Version: 1.0\nRoot-Is-Purelib: true\nTag: py3-none-any\n")
            archive.writestr(entry, "passport: 6\n" if entry.endswith(".yaml") else "")
            archive.writestr(folder + "RECORD", entry + ",,\n")

    wheel("maxitor_plugin_sdk", "maxitor_plugin_sdk/__init__.py")
    wheel("board", "board/maxitor-plugin.yaml")
    wheel("ordinary", "support/base.py")
    shutil.copyfile(delegation_guard.__file__, tmp_path / "maxitor_guard.py")
    (tmp_path / "Dockerfile").write_text(
        f"FROM python:{sys.version_info.major}.{sys.version_info.minor}-slim\n"
        "COPY maxitor_guard.py /maxitor_guard.py\nCOPY *.whl /wheels/\n"
        "RUN python -m pip install --no-index --no-deps /wheels/*.whl\n"
    )
    runner = _runner_with_database()
    for hidden in (False, True):
        if hidden:
            wheel("innocent", "unrelated/maxitor-plugin.yaml")
        image = "maxitor-plugin/review-test:" + uuid4().hex
        await runner._build(image, tmp_path)
        try:
            if hidden:
                with pytest.raises(EnvironmentInstallError, match="plugin distribution"):
                    await runner._verify_sdk(image, 2, 6)
            else:
                await runner._verify_sdk(image, 2, 6)
        finally:
            await docker("image", "rm", image)


def _provider_process(socket, version, gateway):
    """Run only the fixture's own server in a child, with the same guard as a packaged provider."""
    import uvicorn
    from maxitor.core.plugins.delegation_guard import DelegationGuard
    from starlette.responses import JSONResponse

    async def provider(scope, receive, send):
        body = {"entries": [{"key": "7"}], "next": None} if "/lists/" in scope["path"] else {"version": version}
        await JSONResponse(body)(scope, receive, send)

    guarded = DelegationGuard(provider, "catalog", version, gateway)
    config = uvicorn.Config(guarded, lifespan="off", log_level="critical")
    uvicorn.Server(config).run(sockets=[socket])


@pytest.fixture
def isolated_provider():
    import multiprocessing
    import socket
    import time
    from contextlib import contextmanager

    import httpx

    @contextmanager
    def running(version, gateway):
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            address = f"http://127.0.0.1:{listener.getsockname()[1]}"
            child = multiprocessing.get_context("spawn").Process(
                target=_provider_process, args=(listener, version, gateway)
            )
            child.start()
        try:
            with httpx.Client(trust_env=False, timeout=1) as probe:
                deadline = time.monotonic() + 12
                while True:
                    assert child.is_alive() and time.monotonic() < deadline, "fixture failed to start"
                    try:
                        assert probe.get(address + "/health").json() == {"version": version}
                        break
                    except (httpx.ConnectError, httpx.ConnectTimeout):
                        time.sleep(0.03)
            yield address
        finally:
            child.terminate()
            child.join(5)
            if child.is_alive():
                child.kill()
                child.join()
            child.close()

    return running


async def test_retry_rechecks_permission_after_provider_and_verifier_interruptions(isolated_provider):
    import asyncio
    from contextlib import asynccontextmanager

    import httpx
    import uvicorn

    from tests import optional_fixture as f
    from tests.test_plugin_availability import ask

    world = f.pair()
    row = f.selected(world, "catalog")
    version = row["plugin_version_id"]
    processes = world.plugins.tables["plugin_process"]
    backend = next(p for p in processes if p["version_id"] == version and p["kind"] == "backend")
    token = f.issued(world)
    target = "/p/catalog/api/atlas/items?id=7"
    location = {"organization": "atlas", "destination": "/board/summary/7"}

    @asynccontextmanager
    async def verifier(port=0):
        config = uvicorn.Config(world.client.app, host="127.0.0.1", port=port, lifespan="off", log_level="critical")
        server = uvicorn.Server(config)
        task = asyncio.create_task(server.serve())
        try:
            async with asyncio.timeout(5):
                while not server.started:
                    if task.done():
                        await task
                    await asyncio.sleep(0.01)
            yield server.servers[0].sockets[0].getsockname()[1]
        finally:
            server.should_exit = True
            await asyncio.wait_for(task, 5)

    def connected():
        assert row["plugin_version_id"] == version and row["state"] == "enabled"
        assert ask(world, token).json()["available"]
        assert world.client.post(f.BASE + "member-page", json=dict(location, destination="/board")).is_success

    async with verifier() as port:
        gateway = f"http://127.0.0.1:{port}"
        with isolated_provider(version, gateway) as first:
            backend["address"] = first
            assert world.client.post(f.BASE + "member-page", json=location).is_success
        # The port has stopped, then the runner notices and drops its address.
        assert world.client.post(f.BASE + "member-page", json=location).status_code == 502
        processes.remove(backend)
        assert f.exchange(world, token).status_code == 502
        connected()

    with isolated_provider(version, gateway) as restored:
        backend["address"] = restored
        processes.append(backend)
        connected()
        assert world.client.post(f.BASE + "member-page", json=location).is_success
        proof = f.exchange(world, token).json()
        assert proof["address"] == restored
        headers = {"Authorization": "Bearer " + proof["token"]}
        async with httpx.AsyncClient(trust_env=False) as client:
            async def read():
                return await client.get(restored + target, headers=headers)

            unavailable = await read()
            assert unavailable.status_code == 502 and unavailable.content == b""
            connected()
            async with verifier(port):
                assert (await read()).json() == {"version": version}
            assert (await read()).status_code == 502
            world.storage.tables['"user"'][0]["status"] = "blocked"
            async with verifier(port):
                denied = await read()
                assert denied.status_code == 404 and denied.content == b""
                assert f.exchange(world, token).status_code == 404
