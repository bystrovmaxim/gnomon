"""A single changed pixel, endpoint or pane must survive the comparison."""

import copy
import gzip
import hashlib
import json
import shutil
import struct
import zlib

import pytest
import viewer_comparison as comparison
from reference_contract import MODES, sha


def pixel(red):
    def chunk(name, data):
        return struct.pack("!I", len(data)) + name + data + struct.pack("!I", zlib.crc32(name + data))

    header = struct.pack("!2I5B", 1, 1, 8, 2, 0, 0, 0)
    data = zlib.compress(bytes([0, red, 0, 0]))
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", data) + chunk(b"IEND", b"")


def record(path, value):
    path.write_bytes(gzip.compress(json.dumps(value).encode(), mtime=0))


VIEW = {
    "panes": [
        {"hash": "earlier", "objects": [{"kind": "edge", "key": "accepted_user", "path": "M1,2L3,4"}]},
        {"hash": "later", "objects": [{"kind": "edge", "key": "invited_by", "path": "M5,6L7,8"}]},
    ],
    "signs": ["Added 2", "Changed 1", "Removed 0"],
    "link": "?view=domain-erd",
}
ORDER = ["invited_by", "accepted_user", "decided_by"]
TRACE = {"errors": [], "reads": {"sequence": [{"method": "GET", "path": "/diagram", "status": 200}]}}


@pytest.fixture
def pair(tmp_path, monkeypatch):
    reference, candidate = tmp_path / "old", tmp_path / "new"
    index = {}
    for width in (375, 1600):
        for mode in MODES:
            folder = reference / f"chromium/{width}/domain/{mode}"
            folder.mkdir(parents=True)
            record(folder / "original.json.gz", VIEW)
            record(folder / "trace.json.gz", TRACE)
            record(folder / "order.json.gz", ORDER)
            (folder / "original.png").write_bytes(pixel(0))
            for path in folder.iterdir():
                index[path.relative_to(reference).as_posix()] = sha(path)
    data = json.dumps(index).encode()
    (reference / "sha256.json").write_bytes(data)
    manifest = tmp_path / "reference.json"
    manifest.write_text(json.dumps({"evidence": {"sha256": hashlib.sha256(data).hexdigest()}}))
    monkeypatch.setattr(comparison, "MANIFEST", manifest)
    shutil.copytree(reference, candidate)
    return reference, candidate


CASE = "chromium/375/domain/split/"


def compare(pair):
    return comparison.compare(*pair, ["chromium"], ["domain"])


def test_identical_scenes_have_no_differences(pair):
    result = compare(pair)
    assert result == {"cases": 8, "files": 32, "screenshots": 8, "changes": {}, "images": []}


@pytest.mark.parametrize(
    ("mutation", "keys"),
    [
        (lambda scene: scene["panes"][0]["objects"][0].update(key="decided_by"), ["panes"]),
        (lambda scene: scene["panes"][0]["objects"][0].update(path="M2,1L3,4"), ["panes"]),
        (lambda scene: scene["panes"].reverse(), ["panes"]),
        (lambda scene: scene["signs"].pop(), ["signs"]),
        (lambda scene: scene.update(link="?"), ["link"]),
        (lambda scene: scene.update(unexpected=True), ["unexpected"]),
    ],
)
def test_semantics_are_checked_even_when_screenshots_match(pair, mutation, keys):
    name = CASE + "original.json.gz"
    scene = copy.deepcopy(VIEW)
    mutation(scene)
    record(pair[1] / name, scene)
    assert compare(pair)["changes"] == {name: keys}


def test_steps_keep_their_order(pair):
    name = CASE + "order.json.gz"
    record(pair[1] / name, ORDER[::-1])
    assert compare(pair)["changes"] == {name: ["order"]}


def test_one_changed_pixel_needs_review_even_when_semantics_match(pair):
    name = CASE + "original.png"
    (pair[1] / name).write_bytes(pixel(1))
    result = compare(pair)
    assert result["images"] == [name] and not result["changes"]


def test_missing_screenshot_and_modified_reference_are_invalid(pair):
    name = CASE + "original.png"
    (pair[1] / name).unlink()
    with pytest.raises(ValueError, match="Missing"):
        compare(pair)
    for directory in pair:
        (directory / name).write_bytes(pixel(1))
    with pytest.raises(ValueError, match="Modified reference"):
        compare(pair)


def test_read_failure_and_browser_error_are_visible(pair):
    name = CASE + "trace.json.gz"
    record(pair[1] / name, {"errors": [], "reads": {"sequence": []}})
    assert compare(pair)["changes"][name]["missing"] == [("GET", "/diagram", 200)]
    record(pair[1] / name, {**TRACE, "errors": ["Failed to draw"]})
    with pytest.raises(ValueError, match="Page errors"):
        compare(pair)
