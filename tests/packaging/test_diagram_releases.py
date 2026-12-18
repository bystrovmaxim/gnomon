"""Check the drawing inputs against a pin kept outside the package."""

import hashlib
import json
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
PACKAGE = ROOT / "packages/gnomon-graph-viewer"
PIN = ROOT / "packages/maxitor/maxitor-web/client/renderer.lock.json"


def verify(package: Path, pin: Path = PIN) -> bool:
    return subprocess.run(
        ["node", PACKAGE / "scripts/release.mjs", "--check", pin, package],
        capture_output=True,
    ).returncode == 0


def test_exact_content_and_external_pin(diagram_release: Path) -> None:
    manifest = json.loads((diagram_release / "release.json").read_text())
    files = manifest.pop("files")
    assert files == sorted(files)
    assert len(files) == len({name for name, _ in files})
    encoded = json.dumps(files, ensure_ascii=False, separators=(",", ":")).encode()
    assert manifest["sha256"] == hashlib.sha256(encoded).hexdigest()
    assert manifest == json.loads(PIN.read_text())
    assert verify(diagram_release)


@pytest.mark.parametrize("mutation", ["changed", "asset", "missing", "extra", "unsafe", "symlink", "duplicate", "self-approved"])
def test_reject_modified_release(diagram_release: Path, mutation: str) -> None:
    source = diagram_release / "src/index.ts"
    if mutation in ("changed", "self-approved"):
        source.write_text("// changed\n")
    if mutation == "self-approved":
        subprocess.run(["node", PACKAGE / "scripts/release.mjs", "--write", diagram_release], check=True)
        own = json.loads((diagram_release / "release.json").read_text())
        del own["files"]
        (diagram_release / "renderer.lock.json").write_text(json.dumps(own))
        assert not verify(diagram_release, diagram_release / "renderer.lock.json")
    elif mutation == "asset":
        worker = diagram_release / "src/erd/erdLayout.worker.ts"
        worker.write_bytes(worker.read_bytes() + b"\n// altered after approval\n")
    elif mutation == "missing":
        source.unlink()
    elif mutation == "extra":
        (diagram_release / "src/added.css").touch()
    elif mutation == "symlink":
        target = diagram_release.parent / "outside"
        source.rename(target)
        source.symlink_to(target)
    elif mutation in ("unsafe", "duplicate"):
        release = diagram_release / "release.json"
        data = json.loads(release.read_text())
        data["files"].append(["../escape", "0" * 64] if mutation == "unsafe" else data["files"][0])
        release.write_text(json.dumps(data))
    assert not verify(diagram_release)


@pytest.mark.parametrize("name", ["a", "b"])
def test_clean_examples_reproduce_the_reviewed_release(diagram_release: Path, name: str) -> None:
    pin = ROOT / f"packages/maxitor-plugin-diagram-{name}/web/renderer.lock.json"
    assert verify(diagram_release, pin)
    manifest = diagram_release / "release.json"
    manifest.unlink()
    subprocess.run(["node", PACKAGE / "scripts/release.mjs", "--write", diagram_release], check=True)
    assert manifest.read_bytes() == (PACKAGE / "release.json").read_bytes()
    assert verify(diagram_release)


def test_each_drawing_has_a_single_implementation() -> None:
    client = PIN.parent / "src"
    drawing = PACKAGE / "src"
    for path in (
        "lifecycle/LifecycleFsmViewer.tsx",
        "use-cases/UseCaseDiagramViewer.tsx",
        "events/EventsExplorer.tsx",
        "erd/ErdViewer.tsx",
        "erd/erdLayout.worker.ts",
        "map/MapViewer.tsx",
        "map/mapEngine.ts",
    ):
        name = Path(path).name
        assert list(drawing.rglob(name)) == [drawing / path]
        assert not list(client.rglob(name))

    metadata = json.loads((PACKAGE / "package.json").read_text())
    for runtime in ("react", "react-dom"):
        assert runtime in metadata["peerDependencies"]
        assert runtime not in metadata["dependencies"]
    for module in drawing.rglob("*.ts*"):
        source = module.read_text()
        assert 'from "@/' not in source and 'from "next/' not in source and "?url\"" not in source, module
