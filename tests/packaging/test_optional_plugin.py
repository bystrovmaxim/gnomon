"""Offline resolution and package contents of the optional marketplace example."""

import json
import os
import shutil
import subprocess
import tomllib
from email import message_from_bytes
from pathlib import Path
from zipfile import ZipFile

import yaml
from maxitor_plugin_sdk.checks import check_plugin
from packaging.requirements import Requirement
from packaging.utils import canonicalize_name

ROOT = Path(__file__).resolve().parents[2]
DASHBOARD = ROOT / "packages/maxitor-plugin-dashboard"


def test_packaged_consumer_needs_no_provider_distribution(tmp_path: Path) -> None:
    assert check_plugin(DASHBOARD) == []
    env = {k: v for k, v in os.environ.items() if not k.startswith("MAXITOR_")}
    subprocess.run(["uv", "build", "--wheel", "-q", "-o", tmp_path, DASHBOARD], cwd=ROOT, env=env, check=True)
    (wheel,) = tmp_path.glob("*.whl")
    with ZipFile(wheel) as archive:
        package = "maxitor_dashboard/"
        manifest = yaml.safe_load(archive.read(package + "maxitor-plugin.yaml"))
        navigation = yaml.safe_load(archive.read(package + "navigation.yaml"))
        assert manifest["passport"] == 6 and manifest["sdk"] == 2
        assert manifest["dependencies"] == [
            dict(id="io.github.bystrovmaxim.notes", name="notes", optional=True, version=">=0.21,<1")
        ]
        assert navigation["navigation"] == 4
        first, attached = navigation["nodes"]
        assert first["attach"] == "root" and first["page"] == "/" and first["children"][0]["title"] == "Overview"
        assert (
            attached["attach"] == "notes:item" and attached["order"] == 120 and attached["page"] == "/items/{item_id}"
        )
        assert "notes" not in archive.read(package + "web/app/[org]/page.tsx").decode().lower().split("return")[0]
        for path in (
            "web/package-lock.json",
            "web/app/[org]/items/[item_id]/page.tsx",
            "actions/read_item_action.py",
            "event-contract.json",
        ):
            assert archive.read(package + path)
        assert not any(
            "/node_modules/" in path or "/.next/" in path or path.endswith("/schema.yaml")
            for path in archive.namelist()
        )
        metadata = message_from_bytes(
            archive.read(next(name for name in archive.namelist() if name.endswith(".dist-info/METADATA")))
        )
        dependencies = [Requirement(r) for r in metadata.get_all("Requires-Dist", [])]
        assert {r.name for r in dependencies if r.name.startswith("maxitor-")} == {"maxitor-plugin-sdk"}
        evidence = archive.read(package + "event-contract.json")
        assert json.loads(evidence)
    declared = tomllib.loads((DASHBOARD / "pyproject.toml").read_text())["project"]["dependencies"]
    assert {Requirement(r) for r in declared} == set(dependencies)

    # Rebuild the source archive variant without its optional edge or the page that uses it.
    source = tmp_path / "source"
    shutil.copytree(
        DASHBOARD, source, ignore=shutil.ignore_patterns("node_modules", ".next", "__pycache__", "dist", "graph.json")
    )
    module = source / "src/maxitor_dashboard"
    manifest["dependencies"] = []
    navigation["nodes"].pop()
    (module / "maxitor-plugin.yaml").write_text(yaml.safe_dump(manifest))
    (module / "navigation.yaml").write_text(yaml.safe_dump(navigation))
    (module / "event-contract.json").write_bytes(evidence)
    assert check_plugin(source) == []
    plain = tmp_path / "plain"
    subprocess.run(["uv", "build", "--offline", "--wheel", "-q", "-o", plain, source], cwd=ROOT, env=env, check=True)

    # Minimal metadata wheels pin the same direct runtime libraries in both offline resolutions.
    # The repository's regular installation exercise covers their transitive dependencies.
    libraries = tmp_path / "libraries"
    libraries.mkdir()
    versions = {p["name"]: p["version"] for p in tomllib.loads((ROOT / "uv.lock").read_text())["package"]}
    for requirement in dependencies:
        name = canonicalize_name(requirement.name)
        version = versions[name]
        stem = name.replace("-", "_") + "-" + version
        with ZipFile(libraries / (stem + "-py3-none-any.whl"), "w") as archive:
            archive.writestr(stem + ".dist-info/METADATA", f"Metadata-Version: 2.2\nName: {name}\nVersion: {version}\n")
            archive.writestr(
                stem + ".dist-info/WHEEL", "Wheel-Version: 1.0\nRoot-Is-Purelib: true\nTag: py3-none-any\n"
            )
            archive.writestr(stem + ".dist-info/RECORD", "")

    request = tmp_path / "requirements.in"
    request.write_text("maxitor-plugin-dashboard\n")
    outcomes = []
    for folder in (tmp_path, plain):
        run = subprocess.run(
            [
                "uv",
                "pip",
                "compile",
                "--offline",
                "--no-index",
                "--no-cache",
                "--no-header",
                "--no-annotate",
                "--find-links",
                libraries,
                "--find-links",
                folder,
                request,
            ],
            cwd=ROOT,
            env=env,
            check=True,
            capture_output=True,
            text=True,
        )
        outcomes.append(run.stdout.splitlines())
    assert outcomes[0] == outcomes[1]
    assert {canonicalize_name(Requirement(pin).name) for pin in outcomes[0]} == {
        "maxitor-plugin-dashboard",
        *(canonicalize_name(r.name) for r in dependencies),
    }
