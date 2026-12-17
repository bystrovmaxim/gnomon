"""Fixed samples for the stand's capacity and live-history evidence."""

import json
from copy import deepcopy
from pathlib import Path

import pytest

from tests.events_host import capacity as report


def sample(mode="journal"):
    copies = report.MODES[mode]
    return dict(
        mode=mode,
        rate=2,
        seconds=2,
        actions=4,
        accepted=4 if copies else 0,
        completed=4 * copies,
        pending=[0, 0, 0],
        unconfirmed=[0, 0, 0],
        refusals=0,
        drained=0,
        permanent_ids=4 if copies else 0,
        final_deliveries=4 * copies,
        oldest_s=0,
        drain_ms=1,
        action_ms=[1, 2, 2, 10],
        wait_ms=[1] * 4 if copies else [],
        receipt_ms=[2] * (4 * copies),
        reads_ms={k: [2] for k in report.READS} if copies == 2 else {},
    )


def test_rates_use_window_boundaries_not_drain_totals():
    window = sample()
    window.update(completed=4, pending=[0, 2, 4])
    result = report.summarize(window)
    assert result["accepted_s"] == 2 and result["delivered_s"] == 2
    assert result["growth_s"] == 2 and result["state"] == "growing"
    assert result["action_ms"] == {"p50": 2, "p95": 10, "p99": 10, "n": 4}


def test_pressure_and_refusal_are_not_sustainable():
    window = sample()
    window.update(accepted=2, completed=4, unconfirmed=[0, 1, 2])
    assert report.summarize(window)["state"] == "growing"
    assert report.summarize(dict(window, refusals=1))["state"] == "limited"
    assert report.summarize(dict(window, drained=1))["state"] == "undrained"
    assert report.summarize(sample("disabled"))["wait_ms"] is None


@pytest.mark.parametrize(
    "key,value",
    [
        ("receipt_ms", []),
        ("action_ms", [float("nan")] * 4),
        ("wait_ms", [-1] * 4),
        ("seconds", 0),
        ("reads_ms", {}),
        ("permanent_ids", 3),
        ("final_deliveries", 7),
    ],
)
def test_bad_window_is_not_a_capacity_result(key, value):
    with pytest.raises(ValueError):
        report.summarize(dict(sample(), **{key: value}))


def test_same_conditions_and_disabled_baseline_required():
    details = dict(
        cpu="chip",
        memory=1024,
        storage="tmpfs",
        postgres="16",
        runtime="3.12",
        workers=1,
        mix="one invitation",
        caps={"max": 100},
        warmup_s=2,
        hashes={"core": "1" * 64},
        payload_bytes=320,
    )
    windows = [report.summarize(sample(m)) for m in report.MODES]
    assert report.sustainable(details, windows) == {"ordinary": 2, "journal": 2}
    for missing in details:
        with pytest.raises(ValueError):
            report.sustainable({k: v for k, v in details.items() if k != missing}, windows)
    with pytest.raises(ValueError):
        report.sustainable(details, windows[1:])
    with pytest.raises(ValueError):
        report.sustainable(details, [*windows[:-1], dict(windows[-1], seconds=3)])


def test_saved_entries_require_exact_order_identity_times_and_bars():
    expected = [("a", "first"), ("b", "second"), ("c", "last")]
    assert report.match(expected, expected, 3)
    for middle in [expected[0], ("d", "second"), ("b", "other")]:
        with pytest.raises(ValueError):
            report.match(expected, [expected[0], middle, expected[2]], 3)
    with pytest.raises(ValueError):
        report.match(expected, expected, 2)


def browser():
    view = dict(elapsed_ms=5000, paint_ms=400, bytes=200, heap_bytes=512, snapshots=True, complete=True)
    return {n: dict(live=view.copy(), cold=view.copy()) for n in report.SIZES}


def test_five_seconds_is_inclusive_and_a_timeout_is_visible():
    data = browser()
    assert report.largest(data) == 100_000
    data[100_000]["live"]["elapsed_ms"] = 5000.01
    assert report.largest(data) == 10_000
    data[10_000]["cold"] = {"failure": "timeout"}
    assert report.largest(data) == 1000
    data[1000]["live"]["complete"] = False
    assert report.largest(data) is None


def test_no_inference_from_missing_history_data():
    data = browser()
    for metric in data[1000]["cold"]:
        bad = deepcopy(data)
        del bad[1000]["cold"][metric]
        with pytest.raises(ValueError):
            report.largest(bad)
    del data[1000]
    with pytest.raises(ValueError):
        report.largest(data)


def test_mismatched_or_unreported_work_never_counts_as_stable():
    with pytest.raises(ValueError, match="intake"):
        report.summarize(dict(sample(), accepted=3))
    with pytest.raises(ValueError, match="work"):
        report.summarize(dict(sample(), completed=6))
    assert report.summarize(dict(sample(), timeouts=1))["state"] == "busy"


def test_capacity_never_replaces_evidence_or_writes_outside_its_root(tmp_path):
    target = tmp_path / "capacity.json"
    for invalid in (tmp_path.parent / "capacity.json", tmp_path / "other.json"):
        with pytest.raises(ValueError, match="fresh"):
            report.measure(tmp_path, {}, invalid)
    target.write_text("keep")
    with pytest.raises(ValueError, match="fresh"):
        report.measure(tmp_path, {}, target)
    assert target.read_text() == "keep"


def test_nearest_rank_keeps_the_tail():
    assert report.distribution(range(100, 0, -1)) == {"n": 100, "p50": 50, "p95": 95, "p99": 99}


def test_hold_uses_a_rate_actually_stable_for_both_modes():
    windows = [
        dict(mode=mode, rate=rate, state="stable")
        for mode, rates in (("ordinary", [5, 10, 20]), ("journal", [5, 10, 15]))
        for rate in rates
    ]
    assert report.shared_rate(windows) == 10
    with pytest.raises(ValueError, match="No shared"):
        report.shared_rate([w for w in windows if w["rate"] > 10])


def _check_trial_totals(run):
    for samples in (run["windows"], run["hold"], run.get("reference", [])):
        for row in samples:
            copies = report.MODES[row["mode"]]
            assert row["drained"] == 0
            assert row["final_deliveries"] == row["actions"] * copies
            assert row["accepted_s"] == row["accepted"] / row["seconds"]
            assert row["delivered_s"] == row["completed"] / row["seconds"]
            assert row["pending"][-1] + row["completed"] == row["accepted"] * copies


def test_published_results_match_the_stand_and_scope():
    from tests.events_host.build import DEFAULTS

    evidence = Path(__file__).resolve().parents[4] / "specs/091-plugin-events/phase-9-capacity.json"
    run = json.loads(evidence.read_bytes())
    details = run["conditions"]
    assert details["caps"] == {"MAXITOR_EVENTS_" + k: str(v) for k, v in DEFAULTS.items()}
    assert details["pool_max"] == {"core": report.CORE_CONNECTIONS, "intake": 4, "worker": report.WORKER_CONNECTIONS}
    assert report.sustainable(details, run["windows"]) == run["stable_input_s"]
    assert report.sustainable(details, run["hold"]) == run["confirmed_input_s"]
    assert {w["rate"] for w in run["hold"]} == {report.shared_rate(run["windows"])}
    reference = run.get("reference", run["hold"])
    assert {w["rate"] for w in reference} == {report.REFERENCE_RATE}
    assert {w["seconds"] for w in reference} == {6 * report.WINDOW}
    assert {w["mode"] for w in reference} == set(report.MODES)
    _check_trial_totals(run)
    assert run["limits"]["status"] == 429 and not run["limits"]["after"]
    assert [case["count"] for case in run["history"]] == list(report.SIZES)
    for case in run["history"]:
        # The original phase 9 run predates the switch to time-based journal reads.
        observed = case["snapshots"] if "snapshots" in case else case["cards"]
        assert observed == [item[0] for item in case["targets"]]
        assert case["bars"] == case["count"] and len(case["digest"]) == 64
