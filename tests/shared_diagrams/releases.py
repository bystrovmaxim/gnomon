"""Compare the two distributed frontends without changing an installation."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from contextlib import ExitStack
from io import BytesIO
from pathlib import Path
from typing import Any
from uuid import uuid4
from zipfile import ZipFile

from maxitor.core.plugins.frontend_builder import FrontendBuilderController, core_version
from maxitor.core.plugins.plugin_processes import INNER_PORTS
from maxitor.core.plugins.wheel import extract_sources, read_wheel
from reference_contract import sha
from reference_source import PINS, ROOT, WEB, checked_blob

HERE = Path(__file__).resolve().parent
PACKAGE = ROOT / "packages/gnomon-graph-viewer"
VENDOR = Path("vendor") / PACKAGE.name
LOCK = "renderer.lock.json"
R1 = ROOT / WEB / "client" / LOCK
R2 = HERE / "r2.lock.json"
WHEELS = {
    "a": "9c57cbd4a09155c993045aebd5e01f372d9f7a2131e93473525737a35b2aa3e5",
    "b": "62aacd4af2326f332312509acb01aaccf67dfb227ae3161b3892d529c1b43c1d",
}


def check_release(web: Path, pin: Path) -> None:
    if (web / LOCK).read_bytes() != pin.read_bytes():
        raise ValueError("The example changed its renderer pin")
    subprocess.run(
        ["node", PACKAGE / "scripts/release.mjs", "--check", pin, web / VENDOR], check=True, stdout=subprocess.DEVNULL
    )


def unpack(name: str, home: Path, wheels: Path | None) -> Path:
    """Verify the wheel against the reviewed catalog before using either of its inputs."""
    project = f"maxitor-plugin-diagram-{name}"
    if wheels is None:
        wheels = home / "dist"
        subprocess.run(["uv", "build", "-q", "--wheel", "-o", wheels, ROOT / "packages" / project], check=True)
    (wheel,) = wheels.glob(project.replace("-", "_") + "-*.whl")
    data = wheel.read_bytes()
    passport = read_wheel(data, expected_sha256=WHEELS[name]).passport
    if passport["name"] != "diagram_" + name:
        raise ValueError(f"Incorrect example in {wheel.name}")
    web = home / "web"
    extract_sources(data, passport["frontend"]["source"], web)
    check_release(web, R1)
    with ZipFile(BytesIO(data)) as archive:
        for file in ("manifest.json", "diagrams.json.gz"):
            raw = archive.read(f"maxitor_diagram_{name}/resources/{file}")
            if raw != (HERE / "resources" / file).read_bytes():
                raise ValueError(f"Changed private fixture in {wheel.name}")
            (home / file).write_bytes(raw)
    manifest = json.loads((home / "manifest.json").read_bytes())
    if manifest["graphs"] != [pin[1] for pin in PINS] or manifest["sha256"] != sha(home / "diagrams.json.gz"):
        raise ValueError(f"Unapproved graph inputs in {wheel.name}")
    return web


def prepare_r2(original: Path, target: Path) -> None:
    """Build the local patch release with an observable change to the ERD code path."""
    shutil.copytree(original, target)
    for name in ("package.json", "package-lock.json"):
        path = target / name
        data = json.loads(path.read_bytes())
        data["version"] = "1.0.10"
        if name == "package-lock.json":
            data["packages"][""]["version"] = data["version"]
        path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
    canvas = target / "src/erd/parts/ErdGraphvizCanvas/ErdGraphvizCanvas.tsx"
    source = canvas.read_text()
    edge = 'path?.setAttribute("data-erd-edge",'
    if source.count(edge) != 1:
        raise ValueError("Review the ERD release fixture")
    canvas.write_text(source.replace(edge, 'path?.setAttribute("data-erd-target", line.target);\n          ' + edge))
    subprocess.run(["node", PACKAGE / "scripts/release.mjs", "--write", target], check=True, stdout=subprocess.DEVNULL)
    subprocess.run(
        ["node", PACKAGE / "scripts/release.mjs", "--check", R2, target], check=True, stdout=subprocess.DEVNULL
    )


def stage(web: Path, library: Path, pin: Path) -> None:
    """Change exactly the consumer pin and the tree it names."""
    shutil.rmtree(web / VENDOR)
    shutil.copytree(library, web / VENDOR)
    shutil.copyfile(pin, web / LOCK)
    check_release(web, pin)


def check_comparison(report: dict[str, Any]) -> None:
    """Check every browser observation against the approved sources and first two drawings."""
    steps = report["steps"]
    if report["builds"] != ["a", "b", "a", "a"] or len(steps) != 3:
        raise ValueError("Unexpected build sequence")
    initial = steps[0]
    if not initial["b"]["build"] or not re.fullmatch("sha256:[0-9a-f]{64}", initial["b"]["image"]):
        raise ValueError("Missing B output identity")
    if len({page["png"] for page in initial["a"]["pages"]}) != len(PINS):
        raise ValueError("Both graphs produced the same drawing or a drawing is missing")
    for number, (step, selected) in enumerate(zip(steps, (R1, R2, R1), strict=True), 1):
        if any(step["b"][field] != initial["b"][field] for field in ("image", "build")):
            raise ValueError("B output changed")
        for name, pin in (("a", selected), ("b", R1)):
            expected = json.loads(pin.read_bytes())
            pages = step[name]["pages"]
            if len(pages) != len(PINS):
                raise ValueError("Missing graph revision")
            for index, page in enumerate(pages):
                where = f"step {number}, example {name}, revision {index + 1}"
                if (page["version"], page["digest"]) != (expected["version"], expected["sha256"]):
                    raise ValueError(f"Unexpected loaded library at {where}")
                if page["graph"] != PINS[index][1] or page["eventsTable"] != (index == 1):
                    raise ValueError(f"Unexpected graph at {where}")
                if page["ports"] != ["accepted_user", "decided_by", "invited_by"]:
                    raise ValueError(f"Missing invitation relationship at {where}")
                if page["targets"] != ["maxitor.core.entities.UserCoreEntity" if pin == R2 else None] * 3:
                    raise ValueError(f"Unexpected ERD implementation at {where}")
                png = page["png"]
                if not re.fullmatch("[0-9a-f]{64}", png) or png != initial["a"]["pages"][index]["png"]:
                    raise ValueError(f"Changed drawing at {where}")


def docker(*args: str) -> str:
    return subprocess.check_output(["docker", *args], text=True).strip()


def cleanup(*args: str) -> None:
    subprocess.run(["docker", *args], stdout=subprocess.DEVNULL, check=True)


def observe(home: Path, name: str, container: str, step: int, out: Path) -> dict[str, Any]:
    """Read the immutable image ID and open each graph in a fresh browser context."""
    port = docker("port", container, f"{INNER_PORTS['frontend']}/tcp").removeprefix("127.0.0.1:")
    pages = subprocess.check_output(
        [
            "node",
            "--experimental-strip-types",
            "versions.ts",
            name,
            str(int(port)),
            str(out / f"{step}-{name}"),
            *(pin[2] for pin in PINS),
        ],
        cwd=home,
        text=True,
    )
    return {
        "image": docker("inspect", "--format", "{{.Image}}", container),
        "build": docker("exec", container, "cat", "/app/.next/BUILD_ID"),
        "pages": json.loads(pages),
    }


async def compare_releases(home: Path, out: Path, wheels: Path | None) -> None:
    if home.is_relative_to(ROOT) or out.is_relative_to(ROOT):
        raise ValueError("Use an isolated directory outside the checkout")
    for revision, digest, _ in PINS:
        checked_blob(revision, digest)
    if not (ROOT / WEB / "client/node_modules/playwright").is_dir():
        raise RuntimeError("Install the viewer client dependencies first")
    (home / "node_modules").symlink_to(ROOT / WEB / "client/node_modules", target_is_directory=True)
    shutil.copyfile(HERE / "browser/versions.ts", home / "versions.ts")
    sources = {name: unpack(name, home / name, wheels) for name in WHEELS}
    original = shutil.copytree(sources["a"] / VENDOR, home / "r1")
    patch = home / "r2"
    prepare_r2(original, patch)
    builder = FrontendBuilderController(home / "builds", version=f"{core_version()}-{uuid4().hex[:12]}")
    builds: list[str] = []
    steps: list[dict[str, Any]] = []

    async def launch(name: str, pin: Path, stack: ExitStack) -> str:
        schema = f"diagram_{name}_{len(builds)}"
        check_release(sources[name], pin)
        builds.append(name)
        print(f"Building {schema} with renderer {json.loads(pin.read_bytes())['version']}", flush=True)
        image = await builder.build(schema, WHEELS[name], sources[name])
        stack.callback(cleanup, "image", "rm", image)
        check_release(builder.work / schema / "source", pin)
        container = docker(
            "run",
            "--detach",
            "--rm",
            "--read-only",
            "--cap-drop=ALL",
            "--security-opt=no-new-privileges",
            "--publish",
            f"127.0.0.1::{INNER_PORTS['frontend']}",
            image,
        )
        stack.callback(cleanup, "rm", "--force", container)
        return container

    with ExitStack() as shared:
        if await builder.ensure_builder():
            shared.callback(cleanup, "image", "rm", builder.builder_image)
        b: str
        for step, pin in enumerate((R1, R2, R1), 1):
            if step > 1:
                stage(sources["a"], patch if pin == R2 else original, pin)
            with ExitStack() as current:
                a = await launch("a", pin, current)
                if step == 1:
                    b = await launch("b", R1, shared)
                check_release(sources["b"], R1)
                steps.append({key: observe(home, key, server, step, out) for key, server in (("a", a), ("b", b))})
                print(f"Opened both revisions in A and B at step {step}", flush=True)
    report = {"wheels": WHEELS, "builds": builds, "steps": steps}
    (out / "comparison.json").write_text(json.dumps(report, indent=2) + "\n")
    check_comparison(report)
    print(f"Verified R1/R1, R2/R1 and R1/R1 in {out}")
