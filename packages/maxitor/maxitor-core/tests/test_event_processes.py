"""Runtime ownership is decided before actions can write to a process stream."""

from types import SimpleNamespace

import pytest
from maxitor.core.plugins import plugin_processes as processes
from maxitor.core.plugins.event_process import core_machine, writer_settings
from maxitor.core.plugins.plugin_processes import EnvironmentInstallError, Plan, PluginProcessesController
from maxitor.plugin_installer.settings import InstallerSettings
from maxitor.plugin_runner.settings import RunnerSettings
from maxitor_plugin_sdk.events.writer_settings import WriterSettings


def selected(*names):
    return SimpleNamespace(generation="abc", lock=lambda: SimpleNamespace(extensions=[SimpleNamespace(id=n) for n in names]))


@pytest.mark.parametrize("role", ["web", "runner", "installer", "worker"])
@pytest.mark.asyncio
async def test_selected_process_uses_the_shared_endpoint_without_local_storage(tmp_path, monkeypatch, role):
    for selection in (None, selected(), selected("probe")):
        assert writer_settings(selection, role) is None
    with pytest.raises(ValueError, match="KEY_FILE"):
        writer_settings(selected("events"), role)
    key = tmp_path / "key"
    key.write_text("sensitive")
    key.chmod(0o600)
    monkeypatch.setenv(f"MAXITOR_EVENTS_{role.upper()}_KEY_FILE", str(key))
    settings = writer_settings(selected("events"), role)
    assert "sensitive" not in repr(settings)
    assert role in settings.owner
    injected = object()
    async with core_machine(settings, machine=injected) as runtime:
        assert runtime.machine is injected and runtime.sender is None
    async with core_machine(settings) as runtime:
        assert runtime.sender is not None
    async with core_machine(settings) as restarted:
        assert restarted.sender is not None
    assert list(tmp_path.iterdir()) == [key]


def test_process_settings_without_extensions(monkeypatch):
    monkeypatch.delenv("MAXITOR_EXTENSIONS_DIR", raising=False)
    monkeypatch.setenv("MAXITOR_INSTALLER_DSN", "unused")
    monkeypatch.setenv("MAXITOR_CORE_DSN", "unused")
    monkeypatch.setenv("MAXITOR_EVENTS_DRAIN_TIMEOUT_SECONDS", "7")
    settings = InstallerSettings.from_environment()
    assert settings.drain_timeout_seconds == 7 and settings.writer is None
    assert RunnerSettings.from_environment().writer is None
    for value in ("0", "-2", "3.0", " 4"):
        monkeypatch.setenv("MAXITOR_EVENTS_DRAIN_TIMEOUT_SECONDS", value)
        with pytest.raises(ValueError, match="DRAIN_TIMEOUT"):
            InstallerSettings.from_environment()


@pytest.mark.asyncio
async def test_backend_images_validate_the_installed_sdk_without_mounted_storage(monkeypatch, tmp_path, caplog):
    calls = []
    installed = "1"

    async def docker(*args):
        calls.append(args)
        if args[0] == "run":
            assert "--network" in args and "none" in args
            return 0, installed
        return 0, "image"

    monkeypatch.setattr(processes, "docker", docker)
    writer = WriterSettings("deployment", "https://core.invalid", "protected")
    controller = PluginProcessesController(None, None, gateway_url="https://core.invalid", writer=writer)
    legacy = Plan("old:app", None, sdk=1, capture=False)
    modern = Plan("new:app", None, sdk=2, capture=True)
    old = await controller.ensure_images("legacy", "1" * 64, legacy)
    assert not controller.backend_events("v1", old.backend)
    assert "unsupported" in caplog.text
    with pytest.raises(EnvironmentInstallError):
        await controller.ensure_images("modern", "2" * 64, modern)
    installed = "2"
    new = await controller.ensure_images("modern", "2" * 64, modern)
    assert new.backend != old.backend
    flags = controller.backend_events("v2", new.backend)
    assert flags[0] == "--env" and flags[1].startswith("MAXITOR_EVENTS_DEPLOYMENT=")
    assert flags == controller.backend_events("v2", new.backend)
    assert flags != controller.backend_events("v3", new.backend)
    assert len(flags) == 2 and "protected" not in str(flags)
    assert len([call for call in calls if call[0] == "run"]) >= 3

def test_core_records_only_the_declared_invitation_scope():
    from importlib.metadata import version

    from maxitor_plugin_sdk.core_target import select_core
    from maxitor_plugin_sdk.events.event_record import record

    from tests.fakes import World
    from tests.test_invitations import CODE, as_new_account, invite

    contract = select_core(version("maxitor")).writer.contract
    world = World()
    world.signed(world.sign_up())
    assert not [row for _, line in world.logger.lines if (row := record(contract, line))]
    response = world.client.post("/api/v1/organizations", json={"name": "Severny Veter", "code": CODE})
    assert response.status_code == 200
    _, invitation = invite(world, "member@example.com")
    as_new_account(world, "member@example.com")
    response = world.client.post("/api/v1/invitations/accept", json={"invitation_id": invitation["invitation"]["id"]})
    assert response.json() == {"code": CODE}
    rows = [row for _, line in world.logger.lines if (row := record(contract, line))]
    accepted, = [row for row in rows if row["event"] == "InvitationAcceptedEvent"]
    assert accepted["organization_id"] == accepted["fields"]["organization_id"]
    assert accepted["fields"]["invitation_id"] == invitation["invitation"]["id"]
    assert not any("@" in str(row) for row in rows)


@pytest.mark.asyncio
async def test_cached_image_checks_the_resolved_reference_sdk_before_provisioning(monkeypatch):
    installed = "2.3.9"

    async def docker(*args):
        if args[0] == "run":
            assert "--network" in args and "none" in args
            assert "check_image" in args[-1] and ".split(" not in args[-1]
            return 0, installed
        return 0, "cached"

    monkeypatch.setattr(processes, "docker", docker)
    controller = PluginProcessesController(None, None, gateway_url="https://core.invalid")
    current = Plan("stock:app", None, sdk=2, passport=7, references=True)
    await controller.ensure_images("legacy", "0" * 64, Plan("old:app", None, sdk=2, passport=6))
    await controller.ensure_images("plain", "1" * 64, Plan("plain:app", None, sdk=2, passport=7))
    for release in ("2.3.9", "2.4.0rc1", "3.0.0", "invalid"):
        installed = release
        with pytest.raises(EnvironmentInstallError):
            await controller.ensure_images("stock", "a" * 64, current)
    installed = "2.4.0"
    await controller.ensure_images("stock", "a" * 64, current)
