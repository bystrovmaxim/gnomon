# packages/maxitor/maxitor-web/tests/test_plugin_check.py
"""``maxitor plugin check``: the template fits the core it names; each kind of misfit is refused and named."""

from __future__ import annotations

import importlib
import re
import shutil
import socket
import sys
from importlib.metadata import version
from pathlib import Path

import pytest
import yaml
from maxitor.web import launch
from maxitor.web.plugin_check import check, main

INSTALLED = version("maxitor")

TEMPLATE = Path(__file__).resolve().parents[3] / "maxitor-plugin-template"
#: The template's version, as its passport says it: the refusals name it.
VERSION = yaml.safe_load((TEMPLATE / "src" / "maxitor_notes" / "maxitor-plugin.yaml").read_text(encoding="utf-8"))[
    "version"
]
PACKAGE = Path("src/maxitor_notes")


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    monkeypatch.syspath_prepend(str(TEMPLATE.parent / "maxitor-plugin-sdk/tests"))
    monkeypatch.setattr(socket, "getaddrinfo", lambda *_: pytest.fail("network"))
    return importlib.import_module("extension_wheels")


def target(folder, number, passport=None):
    wheels = importlib.import_module("extension_wheels")
    path = folder / f"maxitor-{number}-py3-none-any.whl"
    path.write_bytes(wheels.core(number, passport=passport or wheels.CORE_V2, catalog=None))
    return path


@pytest.fixture
def plugin(tmp_path: Path) -> Path:
    """A copy of the plugin template's package and pyproject.toml."""
    root = tmp_path / "plugin"
    shutil.copytree(TEMPLATE / PACKAGE, root / PACKAGE, ignore=shutil.ignore_patterns("_web", "__pycache__"))
    shutil.copy(TEMPLATE / "pyproject.toml", root / "pyproject.toml")
    return root


def edit(plugin: Path, name: str, key: str, value: object) -> None:
    path = plugin / PACKAGE / name
    document = yaml.safe_load(path.read_text(encoding="utf-8"))
    document[key] = value
    path.write_text(yaml.safe_dump(document, sort_keys=False), encoding="utf-8")


def test_the_template_fits_maxitor_4(plugin: Path) -> None:
    assert check(plugin, "4.17.0", core_wheel=target(plugin, "4.17.0")) == []


@pytest.mark.parametrize("core", ["3.29.0", "4.12.0", "4.16.99", "5.0.0"])
def test_a_core_outside_the_range_is_refused(plugin: Path, core: str) -> None:
    assert check(plugin, core, core_wheel=target(plugin, core)) == [
        f"core_range: io.github.bystrovmaxim.notes {VERSION} needs maxitor >=4.17,<5; this core is maxitor {core}"
    ]


def test_a_format_the_core_does_not_read_is_refused(plugin: Path) -> None:
    edit(plugin, "navigation.yaml", "navigation", 5)
    problems = check(plugin, "4.17.0", core_wheel=target(plugin, "4.17.0"))
    assert problems == [
        "navigation.yaml: navigation format 5 is not read; write format 4, the tree with the way each node opens"
    ]


def test_a_foreign_sdk_major_is_refused(plugin: Path) -> None:
    edit(plugin, "maxitor-plugin.yaml", "sdk", 3)
    assert check(plugin, "4.17.0", core_wheel=target(plugin, "4.17.0")) == [
        f"sdk_major: io.github.bystrovmaxim.notes {VERSION} is built with SDK 3; maxitor 4.17.0 is built with SDK 2"
    ]


def test_a_domain_without_events_is_refused(plugin: Path) -> None:
    domain = plugin / PACKAGE / "notes_domain.py"
    text = domain.read_text(encoding="utf-8")
    without = re.sub(r"\n    events = \(.*?\n    \)\n", "\n", text, flags=re.S)
    assert without != text, "the template's domain lists its events"
    domain.write_text(without, encoding="utf-8")
    assert check(plugin, "4.17.0", core_wheel=target(plugin, "4.17.0")) == [
        "maxitor_notes/notes_domain.py: the domain NotesDomain declares no events"
    ]


def test_the_command_exits_with_the_check(
    plugin: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(
        sys,
        "argv",
        ["maxitor", "plugin", "check", str(plugin), "--core", "4.17.0", "--core-wheel", str(target(plugin, "4.17.0"))],
    )
    with pytest.raises(SystemExit) as fits:
        launch.main()
    assert fits.value.code == 0 and "the plugin fits maxitor 4.17.0" in capsys.readouterr().out
    monkeypatch.setattr(
        sys,
        "argv",
        ["maxitor", "plugin", "check", str(plugin), "--core", "5.0.0", "--core-wheel", str(target(plugin, "5.0.0"))],
    )
    with pytest.raises(SystemExit) as refused:
        launch.main()
    assert refused.value.code == 1 and "core_range:" in capsys.readouterr().out


def dependent(plugin):
    edit(plugin, "maxitor-plugin.yaml", "passport", 4)
    edit(
        plugin,
        "maxitor-plugin.yaml",
        "dependencies",
        [
            {"extension": "probe", "version": ">=1.0,<2"},
            {"extension": "probe_aux", "version": ">=2.0,<3"},
        ],
    )


@pytest.mark.parametrize(
    ("releases", "message"),
    [
        (["probe=1.1.0", "probe_aux=2.1.0"], ""),
        (["probe=1.1.0"], "extension_missing"),
        (["probe=2.0.0", "probe_aux=2.1.0"], "extension_range"),
    ],
)
def test_simulated_inventory(plugin, releases, message, capsys):
    dependent(plugin)
    args = [str(plugin), "--core", INSTALLED]
    for item in releases:
        args.extend(["--extension", item])
    assert main(args) == int(bool(message))
    out = capsys.readouterr().out
    assert message in out
    if message == "extension_missing":
        assert "probe_aux >=2.0,<3" in out and "missing" in out
    if message == "extension_range":
        assert "probe >=1.0,<2" in out and "2.0.0" in out


def test_target_wheel_without_catalog_and_explicit_precedence(plugin, offline, capsys):
    assert not check(plugin, INSTALLED)
    edit(plugin, "maxitor-plugin.yaml", "requires", {"maxitor": ">=4,<5"})
    assert not check(plugin, INSTALLED)
    old = target(plugin, "4.7.0", offline.CORE_470)
    with pytest.raises(ValueError, match="format 2"):
        check(plugin, "4.7.0", core_wheel=old)
    limited = target(plugin, "4.7.0", offline.CORE_V2.replace(b"navigation: [3, 4]", b"navigation: [3]"))
    (refusal,) = check(plugin, "4.7.0", core_wheel=limited)
    assert "navigation in format 4" in refusal and "4.7.0" in refusal
    assert main([str(plugin), "--core", "4.7.0"]) == 2
    err = capsys.readouterr().err
    assert "4.7.0" in err and INSTALLED in err and "--core-wheel" in err
    edit(plugin, "maxitor-plugin.yaml", "passport", 4)
    edit(plugin, "maxitor-plugin.yaml", "dependencies", [{"extension": "probe", "version": ">=1"}])
    for number in ("4.21.1", INSTALLED):
        assert (
            main(
                [
                    str(plugin),
                    "--core",
                    number,
                    "--core-wheel",
                    str(target(plugin, number, offline.CORE_V2.replace(b"[3, 4, 5]", b"[3]"))),
                    "--extension",
                    "probe=1.1.0",
                ]
            )
            == 1
        )
        out = capsys.readouterr().out
        assert (
            "format:" in out
            and "plugin-passport in format 4" in out
            and number in out
            and "extension_missing" not in out
        )
    for path in (old, plugin / "missing.whl", plugin / "pyproject.toml"):
        assert main([str(plugin), "--core", INSTALLED, "--core-wheel", str(path)]) == 1


@pytest.mark.parametrize("item", ["probe=1.0.0", "BAD=1.0.0", "other=abc", "missing", "maxitor=1.0.0"])
def test_malformed_or_duplicate_arguments(plugin, item):
    assert main([str(plugin), "--core", INSTALLED, "--extension", "probe=1.0.0", "--extension", item]) == 2
