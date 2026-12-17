"""Evaluate five matched pairs without rounding, trimming or pooling operations."""

from __future__ import annotations

import json
import math
from collections.abc import Iterator
from itertools import pairwise
from pathlib import Path
from statistics import median
from typing import Any

from reference_contract import CONDITIONS, LIMITS, MANIFEST, check_samples, expected_keys, sha

PAIRS = 5
SIDES = ("reference", "candidate")


def schedule() -> Iterator[tuple[int, str]]:
    for pair in range(1, PAIRS + 1):
        for side in SIDES if pair % 2 else reversed(SIDES):
            yield pair, side


def _follow(name: str, raw: dict, values: dict) -> None:
    labels = {key.split(".")[0] for key in expected_keys(name)}
    final = raw["final"]
    if (
        len(final) != len(labels)
        or {entry["label"] for entry in final} != labels
        or not all(row["same"] is True and row["fits"] is True for row in final)
    ):
        raise ValueError(f"{name}: final drawings or cameras disagree")
    if name == "follow-1000" and raw["tables"] != [1020, 1020]:
        raise ValueError("Incomplete Follow ERD")
    for key, recorded in values.items():
        label, action, metric = key.split(".")
        gesture = raw[label][action]
        start, frame = gesture["start"], gesture["raw"]
        origin = start["input"] + (start["origin"] - frame["origin"])
        motion = action in {"zoom", "pan"}
        samples = frame["motion" if motion else "changes"]
        if not all(map(math.isfinite, samples)) or not math.isfinite(origin):
            raise ValueError(f"{name}/{key}: invalid clock")
        visible = [time for time in samples if time >= origin]
        if len(visible) < (2 if motion else 1) or any(a >= b for a, b in pairwise(visible)):
            raise ValueError(f"{name}/{key}: incomplete visible change")
        value = visible[0] - origin if metric == "shown" else max(b - a for a, b in pairwise(visible))
        if recorded != value:
            raise ValueError(f"{name}/{key}: visible frames do not support measurement")


def validate_run(samples: dict[str, Any]) -> None:
    """Require a real drawing and observer frames in addition to the numeric metrics."""
    try:
        check_samples({key: data["values"] for key, data in samples.items()})
        for name, sample in samples.items():
            raw = sample["raw"]
            if name.startswith("follow"):
                _follow(name, raw, sample["values"])
            elif name == "map":
                if not raw["details"] or sample["values"]["detail"] != max(r["duration"] for r in raw["details"]):
                    raise ValueError("Missing or inconsistent progressive map requests")
            else:
                for phase in ("initial", "cached"):
                    page = raw[phase]
                    if page["tables"] != 1020 or (page["frames"] > 0) != (name != "no-frames"):
                        raise ValueError(f"Incomplete ERD: {name}/{phase}")
    except (KeyError, TypeError, IndexError) as exc:
        raise ValueError(f"Incomplete measurement evidence: {exc}") from exc


def allowance(operation: str, reference: float) -> float:
    """Add the agreed budget to this operation only, at recorded precision."""
    if operation == "overviewBytes":
        return 0
    if operation == "prepare":
        return min(reference * 0.03, 2000)
    if operation == "picture" or operation.endswith(".settled"):
        return 100
    if operation.endswith(".mean"):
        return 2
    if (
        operation in ("hover", "detail")
        or operation.startswith(("near.", "far."))
        or operation.endswith(("Pause", ".frame", ".shown"))
    ):
        return 16.7
    raise ValueError(f"No budget for {operation}")


def assess(runs: list[dict], prior_misses: list[str]) -> dict[str, Any]:
    if [(run.get("pair"), run.get("side")) for run in runs] != list(schedule()):
        raise ValueError("Expected five complete alternating pairs in execution order")
    builds = {run["side"]: run.get("build") for run in runs}
    for run in runs:
        if not run.get("conditions") or run["conditions"] != runs[0]["conditions"]:
            raise ValueError("Changed inputs or measurement conditions")
        if not run.get("build") or run["build"] != builds[run["side"]]:
            raise ValueError("Build changed within the series")
        validate_run(run["samples"])

    results = {}
    slower = []
    over_budget = []
    medians: dict[str, dict[str, dict[str, float]]] = {side: {} for side in SIDES}
    for condition in CONDITIONS:
        for side in SIDES:
            medians[side][condition] = {}
        for operation in sorted(expected_keys(condition)):
            key = condition + "/" + operation
            item: dict[str, Any] = {
                "unit": "bytes" if operation == "overviewBytes" else "ms",
                "limit": LIMITS.get(condition, {}).get(operation),
                "priorMiss": key in prior_misses,
            }
            for side in SIDES:
                values = [run["samples"][condition]["values"][operation] for run in runs if run["side"] == side]
                item[side] = values
                item[side + "Median"] = medians[side][condition][operation] = median(values)
            before, after = item["referenceMedian"], item["candidateMedian"]
            item["delta"] = after - before
            item["allowance"] = allowance(operation, before)
            if after > before:
                slower.append(key)
            if after > before + item["allowance"]:
                over_budget.append(key)
            results[key] = item
    candidate_misses = check_samples(medians["candidate"])
    reference_misses = check_samples(medians["reference"])
    lost = sorted(set(candidate_misses) - (set(prior_misses) & set(reference_misses)))
    for key, item in results.items():
        item["passed"] = key not in over_budget and key not in lost
    return {
        "passed": not over_budget and not lost,
        "overBudget": over_budget,
        "slower": slower,
        "lostTargets": lost,
        "referenceMisses": reference_misses,
        "candidateMisses": candidate_misses,
        "priorMisses": prior_misses,
        "builds": builds,
        "results": results,
    }


def assess_saved(folder: Path) -> dict[str, Any]:
    """Re-evaluate an immutable series without repeating the measurements or replacing its original report."""
    frozen = json.loads(MANIFEST.read_text())
    protocol = json.loads((folder / "protocol.json").read_text())
    fingerprint = sha(folder / "protocol.json")
    if (
        protocol["artifacts"] != sha(folder / "artifacts.json")
        or protocol["pairs"] != PAIRS
        or protocol["limits"] != LIMITS
    ):
        raise ValueError("Changed measurement protocol")
    lock = frozen["conditions"]
    for key, value in lock.items():
        observed = protocol["originalLocks"] if key in ("packageLock", "uvLock") else protocol["environment"]
        if observed[key] != value:
            raise ValueError(f"Changed condition: {key}")
    original = json.loads((folder / "verdict.json").read_text())
    runs = []
    for index, (pair, side) in enumerate(schedule()):
        directory = folder / f"{pair}-{side}"
        run = json.loads((directory / "run.json").read_text())
        if (
            run["conditions"] != fingerprint
            or run["position"] != 1 + index % 2
            or run["path"] != directory.name
            or run != original["runs"][index]
        ):
            raise ValueError(f"Unexpected run metadata: {directory.name}")
        samples = {key: json.loads((directory / f"{key}.json").read_text()) for key in CONDITIONS}
        for condition, sample in samples.items():
            for op, value in sample["values"].items():
                if value != original["results"][condition + "/" + op][side][pair - 1]:
                    raise ValueError(f"Changed value: {directory.name}/{condition}/{op}")
        runs.append({**run, "samples": samples})
    result = assess(runs, frozen["misses"])
    result["runs"] = original["runs"]
    result["originalReport"] = sha(folder / "verdict.json")
    return result
