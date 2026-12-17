"""Focused checks for the locked viewer protocol. No browser or remote server required."""

from __future__ import annotations

import copy
import gzip
import json
import os
from itertools import pairwise, product
from pathlib import Path

import pytest
from reference_contract import (
    CONDITIONS,
    ENGINES,
    FEATURE,
    MANIFEST,
    MODES,
    VIEWS,
    check_matrix,
    check_samples,
    checked_protocol,
    expected_keys,
    sha,
)
from reference_source import BASE, PINS, ROOT, WEB, history


def test_pair_and_retained_identity():
    with history(ROOT / WEB) as source:
        assert source["facts"]["status"] == "changed"
        assert source["facts"]["ports"] == ["accepted_user", "decided_by", "invited_by"]
        assert [source["a"], source["b"]] == [rev for rev, _, _ in PINS]


def test_portrait_and_landscape_matrix():
    rows = [
        dict(engine=engine, width=width, name=name, mode=mode)
        for engine, width, name, mode in product(ENGINES, [375, 1600], VIEWS, MODES)
    ]
    check_matrix(rows)
    with pytest.raises(ValueError, match="case"):
        check_matrix(rows[:-1])
    with pytest.raises(ValueError, match="case"):
        check_matrix([*rows[:-1], rows[0]])


def test_wrong_revision():
    locked = json.loads(MANIFEST.read_text())["conditions"]
    with pytest.raises(ValueError, match="pinned"):
        checked_protocol(PINS[0][0], locked, locked)


def test_changed_environment():
    locked = json.loads(MANIFEST.read_text())["conditions"]
    assert locked["protocol"] == sha(FEATURE / "reference.md")
    checked_protocol(BASE, locked, locked)
    changed = copy.deepcopy(locked)
    changed["versions"]["chromium"]["version"] = "different"
    with pytest.raises(ValueError, match="versions"):
        checked_protocol(BASE, changed, locked)


def test_no_missing_or_invalid_samples():
    values = {key: dict.fromkeys(expected_keys(key), 1.5) for key in CONDITIONS}
    assert not check_samples(values)
    for bad in (float("nan"), float("inf"), 0):
        values["follow"]["map.pan.frame"] = bad
        with pytest.raises(ValueError, match="Invalid"):
            check_samples(values)
    del values["follow"]["map.pan.frame"]
    with pytest.raises(ValueError, match="Missing"):
        check_samples(values)


def test_old_misses_are_visible():
    values = {key: dict.fromkeys(expected_keys(key), 1.5) for key in CONDITIONS}
    values["gv-dot-lr"]["hover"] = 100.01
    assert check_samples(values) == ["gv-dot-lr/hover"]


def test_missing_erd_measurements_fail():
    values = {key: dict.fromkeys(expected_keys(key), 1.5) for key in CONDITIONS}
    values["gv-dot-lr"] = {}
    with pytest.raises(ValueError, match="Missing"):
        check_samples(values)


def test_recorded_results():
    reference = json.loads(MANIFEST.read_text())
    locked = reference["conditions"]
    assert locked["revision"] == BASE
    assert locked["graphs"] == {revision: digest for revision, digest, _ in PINS}
    assert reference["cases"] == len(ENGINES) * 2 * len(VIEWS) * len(MODES)
    assert reference["misses"] == check_samples(reference["values"])
    assert reference["evidence"]["screenshots"] >= reference["cases"]
    assert len(reference["follow"]["follow"]) == 6
    assert len(reference["follow"]["follow-1000"]) == 1


def test_local_evidence():
    """Validate the original raw files when the private evidence location is supplied."""
    if not (folder := os.getenv("DIAGRAM_EVIDENCE")):
        pytest.skip("Set DIAGRAM_EVIDENCE to verify the original browser files")
    out = Path(folder)
    reference = json.loads(MANIFEST.read_text())
    assert sha(out / "sha256.json") == reference["evidence"]["sha256"]
    files = json.loads((out / "sha256.json").read_text())
    assert all(sha(out / name) == digest for name, digest in files.items())
    for engine, width, view, mode in product(ENGINES, (375, 1600), VIEWS, MODES):
        prefix = f"{engine}/{width}/{view}/{mode}/"
        assert prefix + "original.png" in files and prefix + "original.json.gz" in files
        if width == 375 and mode == "split":
            assert prefix + "older.png" in files
        if mode == "b":
            assert prefix + "restored.png" in files
        with gzip.open(out / (prefix + "trace.json.gz")) as stream:
            trace = json.load(stream)
        assert not trace["errors"]
        reads = trace["reads"]["sequence"]
        assert any(read["path"].startswith("/api/history/open") for read in reads)
        fetched = set()
        for read in reads:
            if read["path"].startswith("/api/v1/map/area"):
                if read["status"] == 304:
                    # Firefox revalidates the same area on a saved-link reload.
                    assert read["path"] in fetched
                else:
                    assert read["status"] == 200
                    assert "reads/" + read["body"] + ".gz" in files
                    fetched.add(read["path"])
    for name in CONDITIONS:
        result = json.loads((out / f"{name}.json").read_text())
        assert result["values"] == reference["values"][name]
        if name.startswith("follow"):
            for page in result["raw"]["final"]:
                raw = result["raw"][page["label"]]
                for action in ("pan", "zoom"):
                    sample = raw[action]
                    frames = sample["raw"]["motion"]
                    start = sample["start"]["input"] + (sample["start"]["origin"] - sample["raw"]["origin"])
                    visible = [t for t in frames if t >= start]
                    assert len(visible) >= 2
                    assert sample["delay"] == visible[0] - start
                    assert sample["worst"] == max(b - a for a, b in pairwise(visible))
