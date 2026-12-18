"""Reject incomplete paired captures and slowdowns before formatting any numbers."""

import copy
import json
from pathlib import Path

import pytest
from measurements import allowance, assess, assess_saved, schedule
from reference_contract import CONDITIONS, LIMITS, MANIFEST, expected_keys, sha


def motion():
    return {"start": {"origin": 100, "input": 4}, "raw": {"origin": 101, "motion": [2, 4, 5], "changes": [4]}}


def series():
    samples = {}
    for name in CONDITIONS:
        values = dict.fromkeys(expected_keys(name), 1)
        if name.startswith("follow"):
            labels = sorted({key.split(".")[0] for key in values})
            raw = {label: {} for label in labels}
            for key in values:
                label, action, _ = key.split(".")
                raw[label][action] = motion()
            raw["final"] = [{"label": key, "fits": True, "same": True} for key in labels]
            if name == "follow-1000":
                raw["tables"] = [1020, 1020]
        elif name == "map":
            raw = {"details": [{"duration": 1}]}
        else:
            raw = {key: {"tables": 1020, "frames": int(name != "no-frames")} for key in ("initial", "cached")}
        samples[name] = {"values": values, "raw": raw}
    return [
        {"pair": pair, "side": side, "build": side, "conditions": {"power": "AC"}, "samples": copy.deepcopy(samples)}
        for pair, side in schedule()
    ]


def test_every_pair_alternates_and_the_third_value_decides():
    runs = series()
    assert [r["side"] for r in runs] == ["reference", "candidate", "candidate", "reference"] * 2 + [
        "reference",
        "candidate",
    ]
    for run, value in zip((r for r in runs if r["side"] == "candidate"), [1, 1.000001, 2, 0.1, 3], strict=True):
        run["samples"]["map"]["values"].update(picture=value, prepare=0.25)
    verdict = assess(runs, [])
    assert verdict["slower"] == ["map/picture"]
    assert verdict["results"]["map/picture"]["candidateMedian"] == 1.000001
    assert verdict["passed"] and not verdict["overBudget"]


@pytest.mark.parametrize(
    ("key", "baseline", "budget"),
    [
        ("pan.mean", 13, 2),
        ("zoom.frame", 13, 16.7),
        ("openPause", 19, 16.7),
        ("erd.zoom.shown", 87, 16.7),
        ("erd.pan.frame", 53, 16.7),
        ("detail", 9, 16.7),
        ("near.Action.off", 15, 16.7),
        ("fold.shown", 99, 16.7),
        ("unfold.settled", 706, 100),
        ("picture", 2580, 100),
        ("prepare", 10000, 300),
        ("prepare", 134000, 2000),
        ("overviewBytes", 12000, 0),
    ],
)
def test_each_operation_uses_its_own_budget(key, baseline, budget):
    assert allowance(key, baseline) == budget


def test_no_rounding_or_offsets_at_the_boundary():
    runs = series()
    for run in runs:
        if run["side"] == "candidate":
            run["samples"]["map"]["values"].update(picture=101, prepare=0.1)
    assert assess(runs, [])["passed"]
    for run in runs:
        if run["side"] == "candidate":
            run["samples"]["map"]["values"].update(picture=101.000001)
    result = assess(runs, [])
    assert not result["passed"] and result["overBudget"] == ["map/picture"]


def test_previously_met_limit_cannot_be_lost_on_a_faster_candidate():
    runs = series()
    for run in runs:
        run["samples"]["gv-dot-lr"]["values"]["hover"] = 101 if run["side"] == "candidate" else 102
    verdict = assess(runs, [])
    assert not verdict["slower"]
    assert verdict["lostTargets"] == ["gv-dot-lr/hover"]
    assert not verdict["passed"]
    assert assess(runs, ["gv-dot-lr/hover"])["passed"]


def test_prior_gap_is_still_measured_against_the_paired_budget():
    runs = series()
    for run in runs:
        run["samples"]["gv-dot-lr"]["values"]["hover"] = 103 if run["side"] == "candidate" else 102
    assert assess(runs, ["gv-dot-lr/hover"])["passed"]
    for run in runs:
        if run["side"] == "candidate":
            run["samples"]["gv-dot-lr"]["values"]["hover"] = 119
    assert assess(runs, ["gv-dot-lr/hover"])["overBudget"] == ["gv-dot-lr/hover"]


def test_equal_results_pass_and_visible_delay_is_separate_from_motion():
    runs = series()
    verdict = assess(runs, [])
    assert verdict["passed"]
    assert len(verdict["results"]) == sum(len(expected_keys(key)) for key in CONDITIONS)
    for run in runs:
        if run["side"] == "candidate":
            sample = run["samples"]["follow"]
            sample["raw"]["map"]["pan"]["raw"]["motion"] = [4, 7]
            sample["values"]["map.pan.frame"] = 3
    assert assess(runs, [])["slower"] == ["follow/map.pan.frame"]


@pytest.mark.parametrize(
    "damage",
    [
        lambda runs: runs.pop(),
        lambda runs: runs[2].update(pair=1),
        lambda runs: runs[3].update(side="candidate"),
        lambda runs: runs[3].update(build="different"),
        lambda runs: runs[1]["conditions"].update(power="battery"),
        lambda runs: runs[4]["samples"].pop("follow"),
        lambda runs: runs[5]["samples"]["follow"]["values"].pop("map.zoom.shown"),
        lambda runs: runs[0]["samples"]["follow"]["raw"]["status"]["zoom"]["raw"].update(motion=[2, 4]),
        lambda runs: runs[0]["samples"]["follow"]["raw"]["status"]["zoom"]["raw"].update(motion=[4, 4]),
        lambda runs: runs[2]["samples"]["follow"]["raw"]["erd"]["pan"]["raw"].update(motion=[5, 6]),
        lambda runs: runs[2]["samples"]["follow"]["raw"]["final"][0].update(fits=False),
        lambda runs: runs[2]["samples"]["follow"]["raw"]["final"].pop(),
        lambda runs: runs[3]["samples"]["follow-1000"]["raw"]["erd"]["fold"]["raw"].update(changes=[]),
        lambda runs: runs[4]["samples"]["follow-1000"]["raw"].update(tables=[1020, 1019]),
        lambda runs: runs[5]["samples"]["gv-neato"]["raw"]["cached"].update(tables=1000),
        lambda runs: runs[6]["samples"]["no-frames"]["raw"]["initial"].update(frames=1),
        lambda runs: runs[7]["samples"]["map"]["values"].update(prepare=float("inf")),
        lambda runs: runs[8]["samples"]["map"]["values"].update(picture=float("nan")),
        lambda runs: runs[9]["samples"]["map"]["raw"].update(details=[]),
    ],
)
def test_invalid_series_has_no_verdict(damage):
    runs = series()
    damage(runs)
    with pytest.raises(ValueError):
        assess(runs, [])


def test_reassessment_checks_raw_values_and_preserves_the_original_report(tmp_path: Path):
    lock = json.loads(MANIFEST.read_text())["conditions"]
    (tmp_path / "artifacts.json").write_text("{}")
    protocol = {
        "artifacts": sha(tmp_path / "artifacts.json"),
        "pairs": 5,
        "limits": LIMITS,
        "environment": lock,
        "originalLocks": {key: lock[key] for key in ["uvLock", "packageLock"]},
    }
    (tmp_path / "protocol.json").write_text(json.dumps(protocol))
    runs = series()
    for i, run in enumerate(runs):
        dest = tmp_path / f"{run['pair']}-{run['side']}"
        dest.mkdir()
        run.update(position=i % 2 + 1, conditions=sha(tmp_path / "protocol.json"), path=dest.name)
        for key, entry in run["samples"].items():
            (dest / (key + ".json")).write_text(json.dumps(entry))
        (dest / "run.json").write_text(json.dumps({k: v for k, v in run.items() if k != "samples"}))
    old = assess(runs, [])
    old["runs"] = [{k: v for k, v in run.items() if k != "samples"} for run in runs]
    verdict = tmp_path / "verdict.json"
    verdict.write_text(json.dumps(old))
    previous = sha(verdict)
    assert assess_saved(tmp_path)["originalReport"] == previous == sha(verdict)
    path = tmp_path / "1-reference" / "map.json"
    data = json.loads(path.read_text())
    data["values"]["picture"] += 0.0001
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="Changed value"):
        assess_saved(tmp_path)
