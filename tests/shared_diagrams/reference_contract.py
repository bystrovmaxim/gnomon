"""Validate the frozen inputs, test matrix and single-run evidence for issue 145."""

from __future__ import annotations

import hashlib
import json
import math
import platform
import subprocess
from pathlib import Path
from typing import Any

from reference_source import BASE, PINS, ROOT

FEATURE = ROOT / "specs/092-shared-diagrams"
MANIFEST = FEATURE / "reference.json"
ENGINES = ("chromium", "firefox", "webkit")
LAYOUTS = ("gv-dot-lr", "gv-dot-tb", "gv-neato", "gv-fdp", "gv-circo")
VIEWS = (
    "map",
    "domain",
    "roles",
    "system",
    "status",
    "events",
    "catalog",
    "byEvent",
    "actions",
    *(f"{model}-{layout}" for layout in LAYOUTS for model in ("logical", "physical")),
)
MODES = ("a", "b", "diff", "split")
CONDITIONS = ("map", *LAYOUTS, "no-frames", "follow", "follow-1000")
MOTION = ["zoom.shown", "zoom.frame", "pan.shown", "pan.frame"]
LIMITS = {
    "map": {
        "picture": 1000,
        "prepare": 60000,
        "overviewBytes": 1000000,
        "detail": 200,
        "openPause": 100,
        "coldPause": 100,
        **{f"{g}.frame": 100 for g in ("zoom", "pan")},
        **{f"{g}.mean": 1000 / 60 for g in ("zoom", "pan")},
        **{
            f"{d}.{k}.{switch}": 50
            for d, k in (("near", "Entity"), ("near", "Action"), ("far", "Entity"))
            for switch in ("off", "on")
        },
    },
    "gv-dot-lr": {
        "picture": 3000,
        "openPause": 100,
        "interactionPause": 100,
        "hover": 100,
        "zoom.frame": 33,
        "pan.frame": 33,
        **{f"{k}.shown": 100 for k in ("paint", "fold", "unfold", "filter")},
        **{f"{k}.settled": 1000 for k in ("fold", "unfold", "filter")},
    },
    "follow-1000": {f"erd.{k}.shown": 500 for k in ("paint", "fold", "unfold", "filter")},
}


def sha(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def expected_keys(condition: str) -> set[str]:
    if condition == "map":
        return set(LIMITS["map"]).union(MOTION)
    if condition == "follow":
        return {f"{page}.{key}" for page in ("map", "erd", "domain", "roles", "status", "events") for key in MOTION}
    if condition == "follow-1000":
        return set(LIMITS[condition]).union("erd." + k for k in MOTION)
    operations = ["paint", "filter"]
    if condition != "no-frames":
        operations.extend(["fold", "unfold"])
    return {
        *MOTION,
        "picture",
        "openPause",
        "hover",
        "interactionPause",
        *(f"{op}.{key}" for op in operations for key in ("shown", "settled")),
    }


def require_revision(revision: str) -> None:
    if revision != BASE:
        raise ValueError("Baseline requires the pinned viewer revision")


def checked_protocol(revision: str, observed: dict[str, Any], expected: dict[str, Any]) -> None:
    require_revision(revision)
    if observed.get("revision") != revision or observed != expected:
        changed = [k for k in sorted(observed.keys() | expected.keys()) if observed.get(k) != expected.get(k)]
        raise ValueError(f"Changed reference conditions: {changed}")


def check_matrix(rows: list[dict[str, Any]]) -> None:
    wanted = {
        (engine, width, view, mode) for engine in ENGINES for width in (1600, 375) for view in VIEWS for mode in MODES
    }
    actual = {(row["engine"], row["width"], row["name"], row["mode"]) for row in rows}
    if actual != wanted or len(rows) != len(wanted):
        raise ValueError(f"Missing or duplicated viewer case: {sorted(wanted - actual)[:3]}")


def check_samples(results: dict[str, dict[str, float]]) -> list[str]:
    if set(results) != set(CONDITIONS):
        raise ValueError("Missing measurement condition")
    misses = []
    for condition, values in results.items():
        if not values:
            raise ValueError(f"Missing timing evidence for {condition}")
        if set(values) != expected_keys(condition):
            raise ValueError(f"Missing or unknown metric in {condition}: {set(values) ^ expected_keys(condition)}")
        for name, value in values.items():
            if not math.isfinite(value) or value < 0 or (value == 0 and not name.endswith("Pause")):
                raise ValueError(f"Invalid {condition} {name}")
            limit = LIMITS.get(condition, {}).get(name)
            if limit is not None and (
                value > limit
                or (
                    condition == "map"
                    and value == limit
                    and (
                        name in {"prepare", "picture", "detail", "overviewBytes"} or name.startswith(("near.", "far."))
                    )
                )
            ):
                misses.append(f"{condition}/{name}")
    return misses


def environment(client: Path, browser: dict[str, Any], out: Path) -> dict[str, Any]:
    def command(*args: str) -> str:
        return subprocess.check_output(args, stderr=subprocess.STDOUT, text=True).strip()

    if browser.pop("cases") != [{"name": v, "mode": m} for v in VIEWS for m in MODES] or browser.pop(
        "conditions"
    ) != list(CONDITIONS):
        raise ValueError("Browser and reference matrix differ")
    return {
        "revision": BASE,
        "graphs": {revision: digest for revision, digest, _ in PINS},
        "inputs": {file.name: sha(file) for file in sorted((out / "inputs").glob("*.json"))},
        "protocol": sha(FEATURE / "reference.md"),
        "packageLock": sha(client / "package-lock.json"),
        "uvLock": sha(ROOT / "uv.lock"),
        "aoa": command("git", "-C", str(ROOT / "external/aoa"), "rev-parse", "HEAD"),
        "playwright": json.loads((client / "node_modules/playwright/package.json").read_text())["version"],
        "host": {
            "model": command("sysctl", "-n", "hw.model"),
            "os": command("sw_vers", "-productVersion"),
            "build": command("sw_vers", "-buildVersion"),
            "chip": command("sysctl", "-n", "machdep.cpu.brand_string"),
            "memory": int(command("sysctl", "-n", "hw.memsize")),
            "power": command("pmset", "-g", "batt").splitlines()[0],
            "mode": next(
                line.split()[-1] for line in command("pmset", "-g").splitlines() if line.strip().startswith("powermode")
            ),
        },
        "python": platform.python_version(),
        "graphviz": command("sfdp", "-V"),
        **browser,
        "matrix": {"views": list(VIEWS), "modes": list(MODES), "conditions": list(CONDITIONS)},
        "cache": "private empty server cache, fresh browser per condition, first and repeat in one context",
    }
