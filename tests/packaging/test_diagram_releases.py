"""Check the drawing inputs against a pin kept outside the package."""

import hashlib
import json
import shutil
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


@pytest.fixture
def candidate(tmp_path: Path) -> Path:
    result = tmp_path / PACKAGE.name
    result.mkdir()
    manifest = json.loads((PACKAGE / "release.json").read_text())
    for path, _ in manifest["files"] + [["release.json", None]]:
        target = result / path
        target.parent.mkdir(exist_ok=True, parents=True)
        shutil.copyfile(PACKAGE / path, target)
    return result


def test_exact_content_and_external_pin(candidate: Path) -> None:
    manifest = json.loads((candidate / "release.json").read_text())
    files = manifest.pop("files")
    assert files == sorted(files)
    assert len(files) == len({name for name, _ in files})
    encoded = json.dumps(files, ensure_ascii=False, separators=(",", ":")).encode()
    assert manifest["sha256"] == hashlib.sha256(encoded).hexdigest()
    assert manifest == json.loads(PIN.read_text())
    assert verify(candidate)


@pytest.mark.parametrize("mutation", ["changed", "asset", "missing", "extra", "unsafe", "symlink", "duplicate", "self-approved"])
def test_reject_modified_release(candidate: Path, mutation: str) -> None:
    source = candidate / "src/index.ts"
    if mutation in ("changed", "self-approved"):
        source.write_text("// changed\n")
    if mutation == "self-approved":
        subprocess.run(["node", PACKAGE / "scripts/release.mjs", "--write", candidate], check=True)
        own = json.loads((candidate / "release.json").read_text())
        del own["files"]
        (candidate / "renderer.lock.json").write_text(json.dumps(own))
        assert not verify(candidate, candidate / "renderer.lock.json")
    elif mutation == "asset":
        worker = candidate / "src/erd/erdLayout.worker.ts"
        worker.write_bytes(worker.read_bytes() + b"\n// altered after approval\n")
    elif mutation == "missing":
        source.unlink()
    elif mutation == "extra":
        (candidate / "src/added.css").touch()
    elif mutation == "symlink":
        target = candidate.parent / "outside"
        source.rename(target)
        source.symlink_to(target)
    elif mutation in ("unsafe", "duplicate"):
        release = candidate / "release.json"
        data = json.loads(release.read_text())
        data["files"].append(["../escape", "0" * 64] if mutation == "unsafe" else data["files"][0])
        release.write_text(json.dumps(data))
    assert not verify(candidate)


def test_clean_examples_reproduce_the_reviewed_release(tmp_path: Path) -> None:
    expected = (PACKAGE / "release.json").read_bytes()
    for name in ("a", "b"):
        staged = ROOT / f"packages/maxitor-plugin-diagram-{name}/web/vendor" / PACKAGE.name
        clean = shutil.copytree(staged, tmp_path / name, symlinks=True)
        assert verify(clean)
        manifest = clean / "release.json"
        manifest.unlink()
        subprocess.run(["node", PACKAGE / "scripts/release.mjs", "--write", clean], check=True)
        assert manifest.read_bytes() == expected
        assert verify(clean)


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
