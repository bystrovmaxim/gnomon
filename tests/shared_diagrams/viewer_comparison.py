"""Compare production viewer captures with the immutable reference, without masking the canvas."""

from __future__ import annotations

import gzip
import json
from collections import Counter
from pathlib import Path
from typing import Any

from reference_contract import MANIFEST, MODES, sha


def reviewed_index(reference: Path) -> dict[str, str]:
    index = reference / "sha256.json"
    if sha(index) != json.loads(MANIFEST.read_text())["evidence"]["sha256"]:
        raise ValueError("Unexpected reference index")
    return json.loads(index.read_text())


def _json(path: Path) -> Any:
    return json.loads(gzip.decompress(path.read_bytes()))


def _requests(trace: dict[str, Any]) -> Counter[tuple[str, str, int]]:
    return Counter((row["method"], row["path"], row.get("status", 0)) for row in trace["reads"]["sequence"])


def compare(reference: Path, out: Path, engines: list[str], views: list[str]) -> dict[str, Any]:
    index = reviewed_index(reference)
    cases = [f"{engine}/{width}/{view}/{mode}/" for engine in engines
             for width in (1600, 375) for view in views for mode in MODES]
    files = {name for name in index if name.startswith(tuple(cases))}
    actual = {p.relative_to(out).as_posix() for p in out.glob("*/*/*/*/*") if p.is_file()}
    if not files or files != actual:
        raise ValueError(f"Missing or extra viewer evidence: {sorted(files ^ actual)[:5]}")
    images: list[str] = []
    changes: dict[str, Any] = {}
    for name in sorted(files):
        original, current = reference / name, out / name
        if sha(original) != index[name]:
            raise ValueError(f"Modified reference: {name}")
        if sha(current) == index[name]:
            continue
        if name.endswith(".png"):
            images.append(name)
            continue
        a, b = _json(original), _json(current)
        if name.endswith("/trace.json.gz"):
            if b["errors"]:
                raise ValueError(f"Page errors: {name}")
            older, newer = _requests(a), _requests(b)
            if older != newer:
                changes[name] = {"missing": list((older - newer).elements()), "extra": list((newer - older).elements())}
        elif a != b:
            if isinstance(a, dict) and isinstance(b, dict):
                changes[name] = [key for key in dict.fromkeys([*a, *b])
                                 if key not in a or key not in b or a[key] != b[key]]
            else:
                changes[name] = ["order"]
    return {"cases": len(cases), "files": len(files), "screenshots": sum(p.endswith(".png") for p in files),
            "images": images, "changes": changes}
