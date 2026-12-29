# tests/packaging/test_wheel_install_smoke.py
"""
The built ``maxitor`` wheel: it ships its own tree only, and a clean install of it behaves as published.

The check run builds Maxitor, its SDK, plugins and the events extension in their own dist folders.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tomllib
from collections.abc import Iterable
from email.parser import BytesParser
from pathlib import Path
from zipfile import ZipFile

import pytest
import yaml
from packaging.requirements import Requirement
from packaging.utils import parse_wheel_filename

REPO_ROOT = Path(__file__).resolve().parents[2]

# Each wheel owns just one tree. AOA comes as a declared dependency, never inside either wheel.
_DIST_TREE = {
    "maxitor": "maxitor/",
    "maxitor-plugin-sdk": "maxitor_plugin_sdk/",
    "maxitor-plugin-template": "maxitor_notes/",
    "maxitor-plugin-event-log": "maxitor_event_log/",
    "maxitor-plugin-dashboard": "maxitor_dashboard/",
    "maxitor-plugin-diagram-a": "maxitor_diagram_a/",
    "maxitor-plugin-diagram-b": "maxitor_diagram_b/",
    "maxitor-extension-events": "maxitor_events/",
}


def _which_uv() -> str:
    uv = shutil.which("uv")
    if not uv:
        pytest.fail("uv executable not found on PATH (required for packaging smoke tests)")
    return uv


def _latest_wheel(dist_key: str) -> Path:
    package = Path("packages") / dist_key
    dist_dir = REPO_ROOT / package / "dist"
    if not dist_dir.is_dir():
        source = str(package) if dist_key == "maxitor-extension-events" else f"--package {dist_key}"
        pytest.fail(f"Missing {dist_dir}. Build it with uv build {source} --out-dir {package}/dist")
    version = tomllib.loads((dist_dir.parent / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    wheels = sorted(dist_dir.glob(f"{dist_key.replace('-', '_')}-{version}-*.whl"))
    if not wheels:
        pytest.fail(f"No .whl matching {dist_key!r} under {dist_dir}")
    return wheels[-1]


def _wheel_member_paths(whl: Path) -> list[str]:
    with ZipFile(whl, "r") as zf:
        return zf.namelist()


def _code_paths(names: Iterable[str]) -> list[str]:
    return [n for n in names if ".dist-info/" not in n]


@pytest.mark.parametrize("dist_key", sorted(_DIST_TREE))
def test_wheel_contains_only_its_own_tree(dist_key: str) -> None:
    whl = _latest_wheel(dist_key)
    code = _code_paths(_wheel_member_paths(whl))
    own = _DIST_TREE[dist_key]
    assert any(n.startswith(own) for n in code), f"{whl.name}: missing prefix {own!r} in {code[:30]}"
    assert all(n.startswith(own) for n in code)
    forbidden = {"extensions.yaml", "profile.yaml", "extension-profile.yaml"}
    if dist_key != "maxitor-extension-events":
        forbidden.add("maxitor-extension.yaml")
    for name in code:
        assert not {"fixtures", "maxitor_probe"}.intersection(name.split("/")), name
        assert name.split("/")[-1] not in forbidden, name


@pytest.mark.parametrize(("package", "extra"), [
    ("maxitor", "core"), ("maxitor", "plugins"),
    ("maxitor-plugin-template", ""), ("maxitor-plugin-event-log", ""), ("maxitor-plugin-dashboard", ""),
    ("maxitor-plugin-diagram-a", ""), ("maxitor-plugin-diagram-b", ""),
])
def test_event_sdk_boundary(package: str, extra: str) -> None:
    """Inspect the built distributions, including the markers pip evaluates for each extra."""
    with ZipFile(_latest_wheel(package)) as archive:
        member, = (n for n in archive.namelist() if n.endswith(".dist-info/METADATA"))
        metadata = BytesParser().parsebytes(archive.read(member))
    deps = [
        dep for dep in map(Requirement, metadata.get_all("Requires-Dist", []))
        if not dep.marker or dep.marker.evaluate({"extra": extra})
    ]
    sdk, = (dep for dep in deps if dep.name == "maxitor-plugin-sdk")
    current = parse_wheel_filename(_latest_wheel("maxitor-plugin-sdk").name)[1]
    guarded = package in {"maxitor", "maxitor-plugin-template", "maxitor-plugin-event-log"}
    assert current in sdk.specifier and "2.5.0" in sdk.specifier
    for release in ("2.2.0", "2.3.0", "2.4.0"):
        assert (release in sdk.specifier) == (not guarded)
    assert ("2.1.0" in sdk.specifier) == (not guarded and package != "maxitor-plugin-dashboard")
    assert all(version not in sdk.specifier for version in ("1.11.0", "2.0.0", "3.0.0"))
    assert not {d.name for d in deps} & (set(_DIST_TREE) - {"maxitor", "maxitor-plugin-sdk"})


def test_packaged_reference_contract() -> None:
    """A reviewed owner must ship its declarations. Only the SDK supplies the trusted DDL."""
    packages = REPO_ROOT / "packages"
    with ZipFile(_latest_wheel("maxitor")) as core:
        passport = yaml.safe_load(core.read("maxitor/core/maxitor-core.yaml"))
        assert 7 in passport["reads"]["plugin-passport"]
        migration = "maxitor/core/migrations/plugins/0015_plugin_references.sql"
        assert core.read(migration) == (packages / "maxitor/maxitor-core" / migration).read_bytes()
        assert core.read("maxitor/plugin_installer/reference_backend.py")
    with ZipFile(_latest_wheel("maxitor-plugin-sdk")) as sdk:
        for path in ("schemas/plugin-passport-7.schema.json", "schema/reference-manifest.json",
                     "references/reference_auth_coordinator.py", "references/storage/reference_gateway.py"):
            member = "maxitor_plugin_sdk/" + path
            assert sdk.read(member) == (packages / "maxitor-plugin-sdk/src" / member).read_bytes()
    with ZipFile(_latest_wheel("maxitor-plugin-template")) as notes:
        owner = yaml.safe_load(notes.read("maxitor_notes/maxitor-plugin.yaml"))
        assert owner["passport"] == 7 and owner["references"] == {"version": 1, "targets": ["note"]}
        assert notes.read("maxitor_notes/actions/inventory_published_notes_action.py")
        assert not any(name.endswith("reference-manifest.json") for name in notes.namelist())


def test_dashboard_installs_without_a_provider(tmp_path: Path) -> None:
    wheel = _latest_wheel("maxitor-plugin-dashboard")
    venv = tmp_path / "standalone"
    subprocess.run([_which_uv(), "venv", str(venv)], check=True)
    python = _venv_python(venv)
    subprocess.run([_which_uv(), "pip", "install", f"--python={python}", "--no-index", "--no-deps", str(wheel)], check=True)
    _run_in_venv(python, """
from importlib.metadata import entry_points
from importlib.resources import files
from importlib.util import find_spec
(point,) = entry_points(group="maxitor.plugins")
assert point.name == "dashboard" and find_spec("maxitor_notes") is None
plugin = files(point.load())
for path in ("maxitor-plugin.yaml", "navigation.yaml", "web/package-lock.json", "web/app/[org]/overview/page.tsx"):
    assert plugin.joinpath(path).is_file(), path
""")


def test_separate_events_wheel_matches_the_core_catalog() -> None:
    with ZipFile(_latest_wheel("maxitor")) as core:
        sockets = yaml.safe_load(core.read("maxitor/core/extension-sockets.yaml"))["sockets"]
    path = _latest_wheel("maxitor-extension-events")
    with ZipFile(path) as extension:
        passport = yaml.safe_load(extension.read("maxitor_events/maxitor-extension.yaml"))
        assert passport["id"] == "events" and passport["version"] == str(parse_wheel_filename(path.name)[1])
        expected = {key: set(s["rights"]) for key, s in sockets.items() if "events" in s["consumers"]}
        assert {key: set(value) for key, value in passport["sockets"].items()} == expected
        migrations = REPO_ROOT / "packages/maxitor-extension-events/src/maxitor_events/migrations"
        files = list(migrations.glob("*.sql"))
        assert files
        for source in files:
            assert extension.read(f"maxitor_events/migrations/{source.name}") == source.read_bytes()


@pytest.mark.parametrize("dist_key", ["maxitor-plugin-template", "maxitor-plugin-event-log"])
def test_event_plugin_wheel(tmp_path: Path, dist_key: str) -> None:
    """Review the actual evidence and install each example by itself without application dependencies."""
    from maxitor_plugin_sdk.events.catalog import plugin_evidence

    prefix = _DIST_TREE[dist_key]
    path = _latest_wheel(dist_key)
    with ZipFile(path) as archive:
        name, number, passport, contract = plugin_evidence(archive, prefix+"maxitor-plugin.yaml")
        assert name == dist_key and number == passport["version"]
        assert contract and contract["capture"] and len(contract["receivers"]) == 1
        assert archive.read(prefix+"web/package-lock.json")
        assert not any(part in n for n in archive.namelist() for part in ("/_web/", "/node_modules/", "/.next/"))
    venv=tmp_path / "venv"
    subprocess.run([_which_uv(),"venv",str(venv)],check=True)
    python = _venv_python(venv)
    subprocess.run([_which_uv(),"pip","install",f"--python={python}","--no-deps",str(path)],check=True)
    _run_in_venv(python, f"""
from importlib.metadata import entry_points
from importlib.resources import files
(point,)=entry_points(group="maxitor.plugins")
assert point.name=={passport["name"]!r} and point.value=={prefix.rstrip("/")!r}
assert files(point.load()).joinpath("event-contract.json").is_file()
""")


def test_packaged_extension_data() -> None:
    with ZipFile(_latest_wheel("maxitor")) as archive:
        assert b"CREATE TABLE extension_migrations" in archive.read("maxitor/plugin_installer/extensions/extension_migrations.sql")
        catalog = archive.read("maxitor/core/extension-sockets.yaml")
        assert all(key in catalog for key in (b"events-accept:", b"core-reads:", b"worker:", b"enabled-plugins", b"version-events"))
        assert b"probe-read" not in catalog
        assert b"CREATE TABLE event_service_keys" in archive.read("maxitor/core/migrations/platform/0004_event_service_keys.sql")
        assert not any(name.startswith("maxitor_events/") for name in archive.namelist())
    with ZipFile(_latest_wheel("maxitor-plugin-sdk")) as archive:
        for schema in ("extension-passport", "extension-profile", "core-manifest", "extensions-lock"):
            assert archive.read(f"maxitor_plugin_sdk/schemas/{schema}-1.schema.json")


def _venv_python(venv: Path) -> Path:
    if sys.platform == "win32":
        return venv / "Scripts" / "python.exe"
    return venv / "bin" / "python"


def _uv_pip_install(venv_py: Path, wheels: list[Path]) -> None:
    uv = _which_uv()
    cmd = [uv, "pip", "install", f"--python={venv_py}", *[str(w) for w in wheels]]
    env = {**os.environ, "UV_LINK_MODE": "copy"}
    subprocess.run(cmd, check=True, cwd=str(REPO_ROOT), env=env)


def _run_in_venv(venv_py: Path, code: str) -> None:
    subprocess.run([str(venv_py), "-c", code], check=True, cwd=str(REPO_ROOT))


def test_clean_install_maxitor_brings_no_aoa(tmp_path: Path) -> None:
    """``pip install maxitor`` with no extra is the ``graph-builder`` command alone: no AOA, none of the front's dependencies."""
    venv = tmp_path / "venv"
    subprocess.run([_which_uv(), "venv", str(venv)], check=True, cwd=str(REPO_ROOT))
    vpy = _venv_python(venv)
    _uv_pip_install(vpy, [_latest_wheel("maxitor")])
    installed = subprocess.run(
        [str(vpy), "-c", "import importlib.metadata as m; print('\\n'.join(sorted(d.metadata['Name'].lower() for d in m.distributions())))"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.split()
    optional = {"maxitor-plugin-sdk", "fastapi", "uvicorn", "duckdb", "httpx", "websockets"}
    brought = [d for d in installed if d.startswith("aoa") or d in optional]
    assert brought == [], f"the base install brought {brought}"
    _run_in_venv(
        vpy,
        "from importlib.metadata import distribution; "
        "entry, = [e for e in distribution('maxitor').entry_points if e.name == 'maxitor']; "
        "assert entry.value == 'maxitor.cli.launch:main'; assert callable(entry.load())",
    )
    fixture = REPO_ROOT / "packages" / "maxitor" / "tools" / "graph-builder" / "tests" / "fixtures" / "graph-1.2.json"
    (tmp_path / "graph-builder.toml").write_text(
        f'graph_builder = "1.0"\n\n[[graph]]\nname = "sample"\nbuild = "cat {fixture}"\nfile = "graph.json"\n', encoding="utf-8"
    )
    graph_builder = str(venv / "bin" / "graph-builder")
    subprocess.run([graph_builder, "write"], check=True, cwd=str(tmp_path))
    checked = subprocess.run([graph_builder, "check"], check=True, capture_output=True, text=True, cwd=str(tmp_path)).stdout
    assert checked.startswith("ok sample")
    validated = subprocess.run(
        [graph_builder, "validate", "graph.json"], check=True, capture_output=True, text=True, cwd=str(tmp_path)
    ).stdout
    assert validated.startswith("ok 1.2: ")
    skill = subprocess.run([graph_builder, "skill"], check=True, capture_output=True, text=True, cwd=str(tmp_path)).stdout
    assert skill.startswith("---\nname: aoa-graph-builder-setup\n")


def test_clean_install_maxitor_front_names_its_extra(tmp_path: Path) -> None:
    """Without the ``web`` extra, ``maxitor`` names the extra instead of failing on an import."""
    venv = tmp_path / "venv"
    subprocess.run([_which_uv(), "venv", str(venv)], check=True, cwd=str(REPO_ROOT))
    vpy = _venv_python(venv)
    _uv_pip_install(vpy, [_latest_wheel("maxitor")])
    _run_in_venv(vpy, "import importlib.util as u; import importlib.metadata as m; assert m.version('maxitor'); assert u.find_spec('aoa') is None")
    started = subprocess.run(
        [str(venv / "bin" / "maxitor")], check=False, capture_output=True, text=True, cwd=str(tmp_path)
    )
    assert started.returncode == 2
    assert started.stderr == 'maxitor needs its web part: pip install "maxitor[web]"\n'


@pytest.mark.parametrize("command", ["plugin check", "plugin build", "extension check"])
def test_clean_install_author_command_names_its_extra(tmp_path: Path, command: str) -> None:
    """The dispatcher and the delegated plugin commands give the same installation advice."""
    venv = tmp_path / "venv"
    subprocess.run([_which_uv(), "venv", str(venv)], check=True, cwd=str(REPO_ROOT))
    vpy = _venv_python(venv)
    _uv_pip_install(vpy, [_latest_wheel("maxitor")])
    started = subprocess.run(
        [str(venv / "bin" / "maxitor"), *command.split(), ".", "--core", "4.0.0"], check=False, capture_output=True, text=True, cwd=str(tmp_path)
    )
    assert started.returncode == 2
    assert started.stderr == f'maxitor {command} needs its extra: pip install "maxitor[plugins]"\n'


def test_installed_setup_command(tmp_path: Path) -> None:
    venv = tmp_path / "venv"
    subprocess.run([_which_uv(), "venv", str(venv)], check=True, cwd=str(REPO_ROOT))
    _uv_pip_install(_venv_python(venv), [_latest_wheel("maxitor")])
    command = [str(venv / "bin" / "maxitor"), "setup", "--profile", "absent.yaml"]
    bare = subprocess.run(command, capture_output=True, text=True, cwd=tmp_path, check=False)
    assert bare.returncode == 2 and "maxitor[plugin-installer]" in bare.stderr
    # Keep local AOA pins out of index resolution. The test runner supplies the extra's dependencies.
    site = next(venv.glob("lib/python*/site-packages"))
    paths = [item for item in sys.path if item.endswith("site-packages") or "/external/aoa/" in item]
    (site / "test-dependencies.pth").write_text("\n".join(paths) + "\n", encoding="utf-8")
    subprocess.run(
        [_which_uv(), "pip", "install", f"--python={_venv_python(venv)}", "--no-deps", str(_latest_wheel("maxitor-plugin-sdk"))],
        check=True, cwd=tmp_path
    )
    extra = subprocess.run(command, capture_output=True, text=True, cwd=tmp_path, check=False,
                           env={"MAXITOR_EXTENSIONS_DIR": str(tmp_path / "current"), "MAXITOR_INSTALLER_DSN": "private"})
    assert extra.returncode == 1 and "profile" in extra.stderr and "private" not in extra.stderr


def test_clean_install_repo_graph_port_names_its_extra(tmp_path: Path) -> None:
    """Without the ``repo-graph-port`` extra, ``repo-graph-port`` names the extra instead of failing on an import."""
    venv = tmp_path / "venv"
    subprocess.run([_which_uv(), "venv", str(venv)], check=True, cwd=str(REPO_ROOT))
    vpy = _venv_python(venv)
    _uv_pip_install(vpy, [_latest_wheel("maxitor")])
    started = subprocess.run(
        [str(venv / "bin" / "repo-graph-port")], check=False, capture_output=True, text=True, cwd=str(tmp_path)
    )
    assert started.returncode == 2
    assert started.stderr == 'repo-graph-port needs its extra: pip install "maxitor[repo-graph-port]"\n'
