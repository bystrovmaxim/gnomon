"""Capture or compare production viewers without checking out or editing the user's files."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import socket
import subprocess
import sys
import tarfile
import threading
import time
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory, mkdtemp
from typing import Any

import uvicorn
from measurements import PAIRS, assess, assess_saved, schedule, validate_run
from reference_contract import (
    CONDITIONS,
    ENGINES,
    LIMITS,
    MANIFEST,
    VIEWS,
    check_matrix,
    check_samples,
    checked_protocol,
    environment,
    require_revision,
    sha,
)
from reference_source import BASE, PINS, ROOT, WEB, history
from viewer_comparison import compare, reviewed_index

HERE = Path(__file__).resolve().parent
CLIENT = WEB / "client"
BROWSER = HERE.relative_to(ROOT) / "browser"
SCRIPTS = ["check-layout-determinism.ts", "measure-map.ts", "measure-erd.ts"]


def write(path: Path, obj: Any) -> None:
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False) + "\n")


def build(scratch: Path, out: Path) -> Path:
    archive = scratch / "viewer.tar"
    subprocess.run(
        [
            "git",
            "archive",
            "--output",
            archive,
            BASE,
            WEB,
            "packages/maxitor-tokens",
            "packages/maxitor/tools/repo-graph-port/graph.json",
        ],
        cwd=ROOT,
        check=True,
    )
    with tarfile.open(archive) as source:
        source.extractall(scratch, filter="data")
    client = scratch / CLIENT
    if sha(client.parent / "graph.json") != PINS[1][1]:
        raise ValueError("Unexpected stress source")
    subprocess.run(["npm", "ci", "--prefer-offline", "--no-audit", "--no-fund"], cwd=client, check=True)
    subprocess.run(["npm", "run", "build", "--", "--outDir", "../maxitor/web/static"], cwd=client, check=True)
    shutil.copytree(client.parent / "maxitor/web/static", out / "production")
    shutil.copyfile(client / "package-lock.json", out / "package-lock.json")
    for option in ("30", "--tables=1000"):
        subprocess.run(
            ["node", "scripts/generate-large-graph.ts", "../graph.json", out / "inputs", option], cwd=client, check=True
        )
    # Stage the probes after production compilation. Never overlay a client or server source file.
    shutil.copytree(HERE / "browser", scratch / BROWSER)
    for script in SCRIPTS:
        shutil.copyfile(ROOT / CLIENT / "scripts" / script, client / "scripts" / script)
    (scratch / "node_modules").symlink_to(client / "node_modules", target_is_directory=True)
    return client


class LocalFiles(SimpleHTTPRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:
        pass


@contextmanager
def preview(scratch: Path, out: Path, *, state: Path | None = None) -> Iterator[dict[str, Any]]:
    web = scratch / WEB
    state = state or scratch
    sys.path.insert(0, str(web))
    with history(web) as info:
        os.environ.update(MAXITOR_PUBLIC_PORT=info["port"], MAXITOR_MAP_CACHE=str(state / "map-cache"))
        from maxitor.web.api import app as api

        if not Path(api.__file__).resolve().is_relative_to(web):
            raise ValueError("Viewer server is not the archive")
        # Serve only the generated graphs and the unmodified B blob.
        sources = state / "sources"
        sources.mkdir()
        (sources / "viewer.json").symlink_to(web / "graph.json")
        for file in (out / "inputs").glob("*.json"):
            (sources / file.name).symlink_to(file)
        handler = partial(LocalFiles, directory=str(sources))
        with ThreadingHTTPServer(("127.0.0.1", 0), handler) as files, socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            config = uvicorn.Config(api.create_app(), log_level="warning", access_log=False)
            server = uvicorn.Server(config)
            thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
            front = f"http://127.0.0.1:{sock.getsockname()[1]}"
            thread.start()
            threading.Thread(target=files.serve_forever, daemon=True).start()
            try:
                for _ in range(300):
                    if server.started:
                        break
                    if not thread.is_alive():
                        raise RuntimeError("Local viewer exited")
                    time.sleep(0.1)
                else:
                    raise TimeoutError("Local viewer failed to start")
                write(out / "invitation.json", info["facts"])
                yield {key: info[key] for key in ("a", "b", "history")} | {
                    "data": f"http://127.0.0.1:{files.server_port}",
                    "out": str(out),
                    "front": front,
                }
            finally:
                server.should_exit = True
                files.shutdown()
                thread.join(timeout=15)


def index(out: Path) -> dict[str, Any]:
    files = {p.relative_to(out).as_posix(): sha(p) for p in sorted(out.rglob("*")) if p.is_file()}
    path = out / "sha256.json"
    write(path, files)
    return {
        "index": "$DIAGRAM_EVIDENCE/sha256.json",
        "sha256": sha(path),
        "files": len(files),
        "screenshots": sum(f.endswith(".png") and f.split("/")[0] in ENGINES for f in files),
        "production": "production/",
        "artifacts": {key: value for key, value in files.items() if key.startswith("production/")},
        "journeys": "{engine}/{width}/{view}/{mode}/",
        "bodies": "reads/{sha256}.gz",
        "samples": "{condition}.json",
    }


def capture(scratch: Path, out: Path) -> None:
    client = build(scratch, out)
    cli = ["node", scratch / BROWSER / "run.ts"]
    lock = json.loads(MANIFEST.read_text())["conditions"]

    def verify() -> None:
        versions = json.loads(subprocess.check_output([*cli, "environment"], input=b"{}", cwd=client))
        checked_protocol(BASE, environment(client, versions, out), lock)

    verify()
    write(out / "conditions.json", lock)
    failures = []
    with preview(scratch, out) as config:

        def run(command: str, case: str) -> bool:
            print(f"Starting {command} {case}", flush=True)
            status = subprocess.run([*cli, command, case], cwd=client, input=json.dumps(config), text=True, check=False)
            return status.returncode == 0

        # No screenshot or other browser workload overlaps a measurement.
        for name in CONDITIONS:
            if not run("measure", name):
                failures.append(name)
        with ThreadPoolExecutor(max_workers=len(ENGINES)) as threads:
            for name, ok in zip(ENGINES, threads.map(partial(run, "viewer"), ENGINES), strict=True):
                if not ok:
                    failures.append(name)
    verify()
    if failures:
        raise RuntimeError(f"Incomplete run, retained for diagnosis: {failures}")
    summarize(out)


def summarize(out: Path) -> None:
    lock = json.loads((out / "conditions.json").read_text())
    checked_protocol(BASE, lock, json.loads(MANIFEST.read_text())["conditions"])
    rows = [
        row
        for engine in ENGINES
        for width in (1600, 375)
        for row in json.loads((out / engine / f"{width}.json").read_text())
    ]
    check_matrix(rows)
    timings = {name: json.loads((out / f"{name}.json").read_text()) for name in CONDITIONS}
    values = {name: run["values"] for name, run in timings.items()}
    misses = check_samples(values)
    finals = {key: timings[key]["raw"]["final"] for key in ("follow", "follow-1000")}
    result = {
        "conditions": lock,
        "invitation": json.loads((out / "invitation.json").read_text()),
        "cases": len(rows),
        "build": json.loads((out / "production/build.json").read_text())["build"],
        "evidence": index(out),
        "unit": "ms except overviewBytes",
        "limits": LIMITS,
        "singleCapture": True,
        "values": values,
        "follow": finals,
        "previousMisses": {"issue": 87, "metrics": ["openPause", "hover", "zoom.frame"]},
        "misses": misses,
        "unmeasurableInk": [
            f"{case}/{r['label']}" for case, rows in finals.items() for r in rows if r["inkShare"] is None
        ],
        "priorGaps": [
            "Bulk folding the 1,020-table ERD exceeded the room message limit. The leader rejoined and the follower did not fold.",
            "The invitation ERD comparison has no Removed filter row when the count is zero.",
        ],
    }
    write(out / "reference.json", result)
    print(f"Validated {len(rows)} viewer cases. Reference: {out / 'reference.json'}")


def warm_map(config: dict[str, Any]) -> None:
    """Reproduce the reference Follow run's first read of B, before opening history A."""
    import http.client
    from urllib.parse import urlencode, urlsplit

    front = urlsplit(config["front"])
    query = urlencode({"source": config["data"] + "/viewer.json"})
    connection = http.client.HTTPConnection("127.0.0.1", front.port, timeout=30)
    try:
        for _ in range(150):
            connection.request("GET", "/api/v1/map/overview?" + query)
            response = connection.getresponse()
            if response.status != 200:
                raise RuntimeError(f"Failed to prepare B: {response.status}")
            if json.load(response)["state"] == "ready":
                return
            time.sleep(0.2)
        raise TimeoutError("Preparing the pinned map")
    finally:
        connection.close()


def candidate_build(scratch: Path) -> Path:
    """Build the working sources with just the dependencies a clean consumer installs."""
    package = Path("packages/gnomon-graph-viewer")
    for path in (WEB, package, Path("packages/maxitor-tokens"), BROWSER):
        shutil.copytree(
            ROOT / path, scratch / path,
            ignore=shutil.ignore_patterns("node_modules", "dist", ".vite", "__pycache__", ".pytest_cache", "static"),
        )
    graph = Path("packages/maxitor/tools/repo-graph-port/graph.json")
    (scratch / graph).parent.mkdir(parents=True)
    shutil.copyfile(ROOT / graph, scratch / graph)
    client = scratch / CLIENT
    subprocess.run(["node", scratch / package / "scripts/release.mjs", "--check", client / "renderer.lock.json"], check=True)
    subprocess.run(["npm", "ci", "--prefer-offline", "--no-audit", "--no-fund", "--ignore-scripts"], cwd=client, check=True)
    subprocess.run(["npx", "--no-install", "vite", "build", "--outDir", "../maxitor/web/static"], cwd=client, check=True)
    (scratch / "node_modules").symlink_to(client / "node_modules", target_is_directory=True)
    return client


def viewer(scratch: Path, out: Path, reference: Path, engines: list[str], views: list[str]) -> None:
    reviewed_index(reference)
    client = candidate_build(scratch)
    cli = ["node", scratch / BROWSER / "run.ts"]
    conditions = json.loads(MANIFEST.read_text())["conditions"]
    current = json.loads(subprocess.check_output([*cli, "environment"], input=b"{}", cwd=client))
    for key in ("versions", "node", "headless", "flags", "settings", "screens"):
        if current[key] != conditions[key]:
            raise ValueError(f"Changed reference condition: {key}")
    with preview(scratch, out) as config:
        config["verifyWorker"] = True
        if "map" in views:
            warm_map(config)

        def run(engine: str) -> None:
            subprocess.run([*cli, "viewer", engine, *views], cwd=client, input=json.dumps(config), text=True, check=True)

        with ThreadPoolExecutor(max_workers=len(engines)) as pool:
            list(pool.map(run, engines))
    result = compare(reference, out, engines, views)
    write(out / "comparison.json", result)
    subprocess.run(["node", scratch / BROWSER / "differences.ts", reference, out], cwd=client, check=True)
    print(f"Compared {result['cases']} viewer cases in {out}")
    if result["changes"] or result["images"]:
        raise SystemExit(f"Review {len(result['changes'])} changed records and {len(result['images'])} images in comparison.json")


def measure(scratch: Path, out: Path, reference: Path) -> None:
    """Run alternating production builds on one server implementation with private, cold caches."""
    index_files = reviewed_index(reference)
    frozen = json.loads(MANIFEST.read_text())
    lock = frozen["conditions"]
    originals = {k: v for k, v in index_files.items() if k.startswith(("production/", "inputs/"))}
    for name, digest in originals.items():
        if sha(reference / name) != digest:
            raise ValueError(f"Modified measurement input: {name}")
    if sha(reference / "package-lock.json") != lock["packageLock"] or hashlib.sha256(
        subprocess.check_output(["git", "show", f"{BASE}:uv.lock"], cwd=ROOT)
    ).hexdigest() != lock["uvLock"]:
        raise ValueError("Original dependency lock mismatch")

    client = candidate_build(scratch)
    cli = ["node", scratch / BROWSER / "run.ts"]
    static = client.parent / "maxitor/web/static"
    production = out / "production"
    shutil.move(static, production)
    shutil.copytree(reference / "inputs", out / "inputs")
    sources = {"reference": reference / "production", "candidate": production}

    def digests(folder: Path) -> dict[str, str]:
        return {p.relative_to(folder).as_posix(): sha(p) for p in sorted(folder.rglob("*")) if p.is_file()}

    artifacts = {side: digests(path) for side, path in sources.items()}
    if {"production/" + k: v for k, v in artifacts["reference"].items()} != frozen["evidence"]["artifacts"]:
        raise ValueError("Reference production files changed")
    if sha(client.parent / "graph.json") != PINS[1][1]:
        raise ValueError("Wrong viewer graph")
    write(out / "artifacts.json", artifacts)
    # Both builds use one copy of the probes and server. The extracted client and two new
    # packages changed the project locks. Pin these separately from the historical build.
    expected = {**lock, "packageLock": sha(ROOT / CLIENT / "package-lock.json"), "uvLock": sha(ROOT / "uv.lock")}
    protocol = {
        "environment": expected, "originalLocks": {key: lock[key] for key in ("packageLock", "uvLock")},
        "server": {str(p.relative_to(client.parent)): sha(p) for p in sorted((client.parent / "maxitor").rglob("*.py"))},
        "probes": {name: sha(client / "scripts" / name) for name in SCRIPTS} | digests(scratch / BROWSER),
        "artifacts": sha(out / "artifacts.json"), "pairs": PAIRS, "limits": LIMITS,
    }
    write(out / "protocol.json", protocol)
    protocol_hash = sha(out / "protocol.json")

    def verify() -> None:
        versions = json.loads(subprocess.check_output([*cli, "environment"], input=b"{}", cwd=client))
        checked_protocol(BASE, environment(client, versions, out), expected)

    runs = []
    for pair, side in schedule():
        step = out / f"{pair}-{side}"
        step.mkdir()
        shutil.copytree(sources[side], static)
        if digests(static) != artifacts[side]:
            raise ValueError(f"Changed production assets for {side}")
        build_id = json.loads((static / "build.json").read_text())["build"]
        run = {"pair": pair, "position": 1 + len(runs) % 2, "side": side, "build": build_id,
               "conditions": protocol_hash, "path": step.name}
        write(step / "run.json", run)
        verify()
        with TemporaryDirectory(dir=scratch) as state, preview(scratch, out, state=Path(state)) as config:
            config["out"] = str(step)
            for condition in CONDITIONS:
                print(f"Pair {pair}/{PAIRS} {side} {build_id} {condition}", flush=True)
                subprocess.run([*cli, "measure", condition], input=json.dumps(config), text=True, cwd=client, check=True)
        verify()
        samples = {name: json.loads((step / f"{name}.json").read_text()) for name in CONDITIONS}
        validate_run(samples)
        runs.append({**run, "samples": samples})
        shutil.rmtree(static)
    result = assess(runs, frozen["misses"])
    result["runs"] = [{key: value for key, value in row.items() if key != "samples"} for row in runs]
    report_timings(out, result)


def report_timings(out: Path, result: dict[str, Any]) -> None:
    write(out / "verdict.json", result)
    print(f"Compared {len(result['results'])} operations, {len(result['slower'])} slower medians under {out}")
    if not result["passed"]:
        raise SystemExit(f"{len(result['overBudget'])} operations over budget and {len(result['lostTargets'])} lost targets")


def check_panels(args: argparse.Namespace) -> None:
    """Run against the installed packages. Keep temporary sessions outside the evidence."""
    directory = ROOT / "packages/maxitor/maxitor-core/web/node_modules"
    if not (directory / "playwright").is_dir():
        raise RuntimeError("Start the local Maxitor stand first")
    with TemporaryDirectory(prefix="diagram-readers-") as temp:
        home = Path(temp)
        (home / "node_modules").symlink_to(directory, target_is_directory=True)
        shutil.copytree(HERE / "browser", home / "browser")
        env = dict(os.environ)
        env["MAXITOR_STAND_URL"] = args.local_demo
        env.setdefault("MAXITOR_STAND_OUTBOX", str(ROOT / ".core-stand/outbox"))
        env.setdefault("DEMO_PRIVATE", str(home))
        pin = ROOT / "packages/maxitor-plugin-diagram-a/web/renderer.lock.json"
        env["DRAWING_DIGEST"] = json.loads(pin.read_bytes())["sha256"]
        subprocess.run(["node", "--experimental-strip-types", home / "browser/demo-check.ts", args.command,
                        str(getattr(args, "cycles", 20))], check=True, env=env)


def check_guide() -> None:
    """Exercise the shipped examples with the repository's locked tools and the same fixture as A and B."""
    package = ROOT / "packages/gnomon-graph-viewer"
    modules = package / "node_modules"
    if not (modules / ".bin/vitest").is_file():
        raise RuntimeError("Run npm ci --ignore-scripts in packages/gnomon-graph-viewer first")
    subprocess.run([sys.executable, "-m", "pytest", "-q", "-s", "tests/scripts/test_diagram_guide.py"],
                   cwd=ROOT, check=True)
    with TemporaryDirectory(prefix="diagram-guide-") as scratch:
        packed = subprocess.check_output(
            ["npm", "pack", "--ignore-scripts", "--json", "--pack-destination", scratch], cwd=package,
        )
        archive = Path(scratch) / json.loads(packed)[0]["filename"]
        with tarfile.open(archive) as bundle:
            bundle.extractall(scratch, filter="data")
        shipped = Path(scratch) / "package"
        for entry in [package / "README.md", *sorted((package / "docs").rglob("*"))]:
            if entry.is_file() and not entry.name.endswith(".ru_draft.md"):
                relative = entry.relative_to(package)
                if (shipped / relative).read_bytes() != entry.read_bytes():
                    raise ValueError(f"Different guide content in the package at {relative}")
        (shipped / "node_modules").symlink_to(modules, target_is_directory=True)
        (shipped / "tests").mkdir()
        for name in ("lifecycle.test.ts", "contract.test.ts"):
            shutil.copyfile(package / "tests" / name, shipped / "tests" / name)
        env = dict(os.environ, DIAGRAM_FIXTURE=str(HERE / "resources/diagrams.json.gz"))
        subprocess.run([modules / ".bin/tsc", "-p", "docs/examples/tsconfig.json"], cwd=shipped, check=True)
        subprocess.run([modules / ".bin/vitest", "run", "--environment", "jsdom", "docs/examples", "tests"],
                       cwd=shipped, env=env, check=True)
    print("Guide verified")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("guide", help="Check documentation and run the packed examples")
    baseline = commands.add_parser("baseline")
    baseline.add_argument("--ref", required=True)
    baseline.add_argument("--out", type=Path, required=True)
    current = commands.add_parser("viewer")
    current.add_argument("--reference", type=Path, required=True)
    current.add_argument("--out", type=Path)
    current.add_argument("--engine", nargs="+", choices=ENGINES, default=list(ENGINES))
    current.add_argument("--view", nargs="+", choices=VIEWS, default=list(VIEWS))
    timing = commands.add_parser("measure")
    timing.add_argument("--reference", type=Path, required=True)
    timing.add_argument("--out", type=Path)
    timing.add_argument("--pairs", type=int, choices=[PAIRS], required=True)
    assessment = commands.add_parser("assess")
    assessment.add_argument("--samples", type=Path, required=True)
    assessment.add_argument("--out", type=Path)
    versions = commands.add_parser("library-versions")
    versions.add_argument("--wheels", type=Path, help="Use an existing pair of reviewed wheels")
    versions.add_argument("--out", type=Path)
    for name in ("plugins", "isolation", "follow"):
        demo = commands.add_parser(name)
        demo.add_argument("--local-demo", default=os.getenv("MAXITOR_STAND_URL", "http://localhost:3000"))
        if name == "isolation":
            demo.add_argument("--cycles", type=int, default=20)
    args = parser.parse_args()
    if args.command == "guide":
        check_guide()
        return
    if args.command in {"plugins", "isolation", "follow"}:
        check_panels(args)
        return
    if args.command == "baseline":
        require_revision(args.ref)
    out = args.out.resolve() if args.out else Path(mkdtemp(prefix="gnomon-comparison-")).resolve()
    out.mkdir(mode=0o700, parents=True, exist_ok=True)
    if any(out.iterdir()):
        parser.error("Use an empty evidence folder. Existing evidence is immutable.")
    if args.command == "assess":
        report_timings(out, assess_saved(args.samples.resolve()))
        return
    if args.command == "library-versions":
        import asyncio

        from releases import compare_releases

        with TemporaryDirectory(prefix="gnomon-releases-") as scratch:
            asyncio.run(compare_releases(Path(scratch).resolve(), out, args.wheels))
        return
    with TemporaryDirectory(prefix="gnomon-baseline-") as scratch:
        if args.command == "measure":
            measure(Path(scratch).resolve(), out, args.reference.resolve())
        elif args.command == "viewer":
            viewer(Path(scratch).resolve(), out, args.reference.resolve(), args.engine, args.view)
        else:
            capture(Path(scratch).resolve(), out)


if __name__ == "__main__":
    main()
