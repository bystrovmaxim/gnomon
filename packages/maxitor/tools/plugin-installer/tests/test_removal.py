"""Cleanup limits are process settings supplied only through declared installer context keys."""

import json
import subprocess
import sys
from typing import Any

import pytest
from maxitor.core.plugins.installer_role import InstallerRole
from maxitor.plugin_installer.installer_context import INSTALLER, installer_context
from maxitor.plugin_installer.settings import InstallerSettings

from aoa.action_machine.context.context_view import ContextView
from aoa.action_machine.intents.context_requires.context_requires_resolver import ContextRequiresResolver


def test_removal_limits_are_validated_once_and_bound_per_installer(monkeypatch: Any) -> None:
    monkeypatch.setenv("MAXITOR_INSTALLER_DSN", "postgresql://unused")
    monkeypatch.delenv("MAXITOR_REMOVAL_BATCH_SIZE", raising=False)
    monkeypatch.delenv("MAXITOR_REMOVAL_PAUSE_MS", raising=False)
    defaults = InstallerSettings.from_environment(preparing=True)
    assert (defaults.removal_batch_size, defaults.removal_pause_ms) == (1000, 50)
    monkeypatch.setenv("MAXITOR_REMOVAL_BATCH_SIZE", "17")
    monkeypatch.setenv("MAXITOR_REMOVAL_PAUSE_MS", "0")
    selected = InstallerSettings.from_environment(preparing=True)
    custom = installer_context(selected)
    monkeypatch.setenv("MAXITOR_REMOVAL_BATCH_SIZE", "99")
    ordinary = installer_context(defaults)
    keys = frozenset(("env.removal_batch_size", "env.removal_pause_ms"))
    assert custom.user.roles == (InstallerRole,) and custom.user == ordinary.user == INSTALLER.user
    assert {key: ContextView(custom, keys).get(key) for key in keys} == {
        "env.removal_batch_size": 17, "env.removal_pause_ms": 0,
    }
    assert {key: ContextView(ordinary, keys).get(key) for key in keys} == {
        "env.removal_batch_size": 1000, "env.removal_pause_ms": 50,
    }
    assert custom.resolve("env.dsn") is None and INSTALLER.resolve("env.removal_batch_size") is None


@pytest.mark.parametrize("name", ["MAXITOR_REMOVAL_BATCH_SIZE", "MAXITOR_REMOVAL_PAUSE_MS"])
@pytest.mark.parametrize("value", ["-1", "2.5", "1e2", " 12", "٣", "false", ""])
def test_invalid_removal_environment_stops_startup(monkeypatch: Any, name: str, value: str) -> None:
    monkeypatch.setenv("MAXITOR_INSTALLER_DSN", "postgresql://unused")
    monkeypatch.setenv(name, value)
    with pytest.raises(ValueError, match=name):
        InstallerSettings.from_environment(preparing=True)


def test_zero_batch_and_noninteger_settings_cannot_enter_worker_context(monkeypatch: Any) -> None:
    monkeypatch.setenv("MAXITOR_INSTALLER_DSN", "postgresql://unused")
    monkeypatch.setenv("MAXITOR_REMOVAL_BATCH_SIZE", "0")
    with pytest.raises(ValueError, match="MAXITOR_REMOVAL_BATCH_SIZE"):
        InstallerSettings.from_environment(preparing=True)
    for invalid in (False, 1.5, "1", -1):
        with pytest.raises(ValueError, match="removal_batch_size"):
            InstallerSettings(dsn="postgresql://unused", removal_batch_size=invalid)  # type: ignore[arg-type]
        with pytest.raises(ValueError, match="removal_pause_ms"):
            InstallerSettings(dsn="postgresql://unused", removal_pause_ms=invalid)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="removal_batch_size"):
        InstallerSettings(dsn="postgresql://unused", removal_batch_size=0)


def test_installer_graph_contains_exactly_the_declared_cleanup_providers_without_values(monkeypatch: Any) -> None:
    from maxitor.core.plugins.actions.run_plugin_removal_action import RunPluginRemovalAction

    monkeypatch.setenv("MAXITOR_REMOVAL_BATCH_SIZE", "923017")
    monkeypatch.setenv("MAXITOR_REMOVAL_PAUSE_MS", "723011")
    monkeypatch.setenv("MAXITOR_INSTALLER_DSN", "postgresql://not-in-the-graph")
    context = installer_context(InstallerSettings.from_environment(preparing=True))
    declared = {
        (name, key) for name, method in vars(RunPluginRemovalAction).items() if callable(method)
        for key in ContextRequiresResolver.resolve_required_context_keys(method) if key.startswith("env.")
    }
    keys = {key for _, key in declared}
    assert keys == {"env.removal_batch_size", "env.removal_pause_ms"}
    assert {context.resolve(key) for key in keys} == {923017, 723011}
    assert {f"env.{key}" for key in getattr(type(context), "__env_entries__", {})} == keys
    graph = subprocess.run(
        [sys.executable, "-m", "maxitor.plugin_installer.build_graph"], check=True, capture_output=True, timeout=60,
    ).stdout
    nodes = json.loads(graph)["nodes"]
    required = [
        n for n in nodes if n["type"] == "RequiredContext" and ".RunPluginRemovalAction:" in n["id"]
        and n["label"].startswith("env.")
    ]
    action = f"{RunPluginRemovalAction.__module__}.{RunPluginRemovalAction.__qualname__}"
    assert len(required) == len(declared)
    assert {(n["id"], n["label"]) for n in required} == {(f"{action}:{name}:reqctx:{key}", key) for name, key in declared}
    assert all(n["properties"] == {"key": n["label"]} for n in required)
    assert all(word not in graph for word in (b"923017", b"723011", b"not-in-the-graph"))
