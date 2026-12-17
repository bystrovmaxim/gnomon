"""Measure fixed windows and check independent delivery and browser evidence."""

import asyncio
import hashlib
import json
import math
import platform

import yaml

from . import installation

MODES = {"disabled": 0, "ordinary": 1, "journal": 2}
SIZES = (1_000, 10_000, 100_000)
READS = ("entries", "bars")
IDLE_SECONDS = 0.25
WARMUP = 2
WINDOW = 4
REFERENCE_RATE = 10
CORE_CONNECTIONS = 10
WORKER_CONNECTIONS = 4
RATES = (2, 5, 10, 15, 20, 25, 30, 35, 40, 60, 80)
DETAILS = (
    "cpu",
    "memory",
    "storage",
    "postgres",
    "runtime",
    "workers",
    "mix",
    "caps",
    "warmup_s",
    "hashes",
    "payload_bytes",
)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def number(value):
    return type(value) in (float, int) and math.isfinite(value) and value >= 0


def distribution(samples):
    """Use the nearest rank, including the slowest request in small samples."""
    require(samples and all(map(number, samples)), "Missing or invalid timing")
    ordered = sorted(samples)
    return {
        "n": len(samples),
        **{f"p{p}": round(ordered[math.ceil(len(samples) * p / 100) - 1], 3) for p in (50, 95, 99)},
    }


def _backlog_state(row, copies, backlog):
    # One idle poll may still contain the last scheduled events when a window closes.
    allowance = copies * math.ceil(row["rate"] * IDLE_SECONDS)
    if row["drained"]:
        state = "undrained"
    elif row["refusals"]:
        state = "limited"
    elif backlog[-1] > allowance and backlog[-1] > backlog[1] > 0:
        state = "growing"
    elif max(backlog) > allowance or row.get("timeouts"):
        state = "busy"
    else:
        state = "stable"
    return state


def summarize(row):
    """Account for all effects after drain but never charge drain completions to a faster window."""
    mode = row["mode"]
    copies = MODES[mode]
    seconds = row["seconds"]
    count = row["actions"]
    require(seconds > 0 and count == row["rate"] * seconds and count > 0, "Invalid window")
    expected = count if copies else 0
    require(
        row["permanent_ids"] == expected and row["final_deliveries"] == copies * count, "Missing or duplicate effect"
    )
    require(0 <= row["accepted"] <= expected and 0 <= row["completed"] <= count * copies, "Invalid throughput")
    for key in ("pending", "unconfirmed"):
        require(len(row[key]) == 3 and row[key][0] == 0 and all(map(number, row[key])), "Missing backlog sample")
    require(all(number(row[k]) for k in ("oldest_s", "drained", "drain_ms", "refusals")), "Invalid backlog")
    backlog = [a + b * copies for a, b in zip(row["pending"], row["unconfirmed"], strict=True)]
    require(row["unconfirmed"][-1] == expected - row["accepted"], "Unaccounted intake")
    require(backlog[-1] == count * copies - row["completed"], "Unaccounted work")
    state = _backlog_state(row, copies, backlog)
    result = {k: v for k, v in row.items() if k not in ("action_ms", "wait_ms", "receipt_ms", "reads_ms")}
    for key, n in (("action_ms", count), ("wait_ms", expected), ("receipt_ms", count * copies)):
        require(len(row[key]) == n, "Missing timing samples")
        result[key] = distribution(row[key]) if n else None
    require(set(row["reads_ms"]) == (set(READS) if mode == "journal" else set()), "Incomplete history workload")
    return dict(
        result,
        state=state,
        accepted_s=row["accepted"] / seconds,
        delivered_s=row["completed"] / seconds,
        growth_s=backlog[-1] / seconds,
        reads_ms={k: distribution(v) for k, v in row["reads_ms"].items()},
    )


def sustainable(details, windows):
    require(all(details.get(k) for k in DETAILS), "Missing machine or workload details")
    require(windows and len({w["seconds"] for w in windows}) == 1, "Unequal windows")
    for rate in {w["rate"] for w in windows}:
        require(sorted(w["mode"] for w in windows if w["rate"] == rate) == sorted(MODES), "Unmatched baseline")
    return {
        mode: max((w["rate"] for w in windows if w["mode"] == mode and w["state"] == "stable"), default=None)
        for mode in MODES
        if mode != "disabled"
    }


def match(expected, openings, total):
    require(expected and len(expected) == total and expected == openings, "History mismatch")
    require(len({item[0] for item in expected}) == total, "Duplicate journal entry")
    return hashlib.sha256(json.dumps(expected, separators=(",", ":")).encode()).hexdigest()


def largest(data):
    """Never infer browser success from an API run or skip a missing measurement."""
    require(set(data) == set(SIZES), "Missing browser size")
    passed = []
    for size in SIZES:
        good = True
        for view in ("live", "cold"):
            sample = data[size].get(view, {})
            if sample.get("failure"):
                good = False
                continue
            require(
                all(number(sample.get(k)) for k in ("elapsed_ms", "paint_ms", "bytes", "heap_bytes"))
                and sample["bytes"] > 0
                and sample["heap_bytes"] > 0
                and all(type(sample.get(k)) is bool for k in ("snapshots", "complete")),
                "Missing browser metric",
            )
            good &= sample["complete"] and sample["snapshots"] and (view == "cold" or sample["elapsed_ms"] <= 5000)
        if good:
            passed.append(size)
    return max(passed, default=None)


def conditions(root, state):
    from .build import digest

    config = yaml.safe_load((root / "events.yaml").read_bytes())
    info = installation.docker("info", "--format", "{{.NCPU}} {{.MemTotal}}").split()
    db = installation.verify(state, "db")
    artifacts = {}
    for folder, pattern in (("bundle", "maxitor-*.whl"), ("bundle", "maxitor_plugin_sdk-*.whl"), ("wheels", "*.whl")):
        for wheel in sorted((root / folder).glob(pattern)):
            artifacts[wheel.name] = digest(wheel)
    require(len(artifacts) == 5, "Expected the core, SDK, extension and both plugin wheels")
    return dict(
        cpu=platform.machine(),
        docker_cpus=int(info[0]),
        memory=int(info[1]),
        storage="Docker tmpfs, synchronous_commit on",
        postgres=installation.docker("exec", db, "postgres", "--version"),
        runtime=platform.python_version(),
        workers=1,
        loops=2,
        pool_max=dict(core=CORE_CONNECTIONS, intake=4, worker=WORKER_CONNECTIONS),
        transport="ASGI intake and private signed plugin adapters",
        mix="One AOA InvitationAcceptedEvent per action, Atlas, Notes and optional Event Log",
        caps=config["extensions"][0]["settings"],
        warmup_s=WARMUP,
        warmup_rate=2,
        hashes=artifacts,
    )


def shared_rate(windows):
    """Use the same tested stable rate across both enabled modes, including noisy ramps with gaps."""
    stable = [
        {w["rate"] for w in windows if w["mode"] == mode and w["state"] == "stable"}
        for mode, copies in MODES.items()
        if copies
    ]
    shared = set.intersection(*stable)
    require(shared, "No shared sustainable input")
    return max(shared)


async def hold(root, state, details, rate):
    """Repeat a fixed input for three times the original duration on exactly the same installation."""
    from . import capacity_load

    require(
        conditions(root, state) == {k: v for k, v in details.items() if k != "payload_bytes"}, "Different installation"
    )
    trials = []
    for mode in MODES:
        trial = await capacity_load.trial(root, state, details["caps"], mode, rate, window=3 * WINDOW)
        trials.append(trial)
        print("Held", mode, rate, trial["state"], trial["pending"], trial["unconfirmed"], flush=True)
        require(trial["payload_bytes"] == ([] if not MODES[mode] else [details["payload_bytes"]]), "Unequal payloads")
    return trials


async def confirm(root, state, report):
    """Confirm the ramp and keep the earlier 10/s workload for a fixed comparison across runs."""
    details = report["conditions"]
    rate = shared_rate(report["windows"])
    report["hold"] = await hold(root, state, details, rate)
    report["confirmed_input_s"] = sustainable(details, report["hold"])
    if rate != REFERENCE_RATE:
        report["reference"] = await hold(root, state, details, REFERENCE_RATE)


async def run(root, state):
    from . import capacity_history, capacity_load

    details = conditions(root, state)
    windows = []
    for rate in RATES:
        for mode in MODES:
            row = await capacity_load.trial(root, state, details["caps"], mode, rate)
            windows.append(row)
            progress = installation.safe(json.dumps(dict(conditions=details, window=row), allow_nan=False), {})
            with (root / "capacity-windows.jsonl").open("a") as stream:
                stream.write(progress + "\n")
            print("Measured", mode, rate, row["state"], row["pending"], row["unconfirmed"], flush=True)
        if all(w["state"] == "growing" for w in windows[-2:]):
            break
    require(any(w["state"] == "growing" for w in windows), "No sustained backlog reached")
    sizes = {size for w in windows for size in w["payload_bytes"]}
    require(len(sizes) == 1, "Unequal payloads")
    details["payload_bytes"] = sizes.pop()
    result = dict(conditions=details, windows=windows, stable_input_s=sustainable(details, windows))
    await confirm(root, state, result)
    result["limits"] = await capacity_load.limits(root, state, details["caps"])
    result["history"] = []
    for size in SIZES:
        measured = await capacity_history.measure(root, state, size)
        result["history"].append(measured)
        print("Measured journal history", size, flush=True)
    require(conditions(root, state)["hashes"] == details["hashes"], "Release changed during measurement")
    return result


def measure(root, state, output):
    require(
        output.absolute() == root / "capacity.json"
        and not output.is_symlink()
        and not output.exists()
        and not (root / "capacity-windows.jsonl").exists()
        and not (root / "capacity-windows.jsonl").is_symlink(),
        "Use a fresh capacity.json in the private run directory",
    )
    result = asyncio.run(run(root, state))
    report = installation.safe(json.dumps(result, indent=2, allow_nan=False), {})
    with output.open("x") as stream:
        stream.write(report + "\n")
    print("Sustainable input per second", result["stable_input_s"])
