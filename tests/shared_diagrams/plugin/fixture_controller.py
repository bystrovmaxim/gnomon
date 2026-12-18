"""Resolve an authorized operation against an immutable, packaged fixture."""

from __future__ import annotations

import gzip
import hashlib
import json
from collections.abc import Callable
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from typing import Any

from aoa.action_machine.intents.meta import meta
from aoa.action_machine.resources import BaseController

from .pages import PAGE_FAMILIES

FIXTURE = "diagrams"
ROOT = Path(__file__).parent
PAIRED = frozenset(("changes", "compare", "inside", "differences"))
PERMITTED = {
    "lifecycle_fsm": {"lifecycle"}, "erd": {"entities", "domains", "kinds"},
    "use_case": {"domains", "useCases", "inside"}, "use_case_all": {"domains", "useCases", "inside"},
    "events": {"events"}, "events_all": {"events"}, "interchange_graph": {"overview", "area", "changes"},
}
COMMON = {"sidebar", "card", "lifecycle", "compare", "differences"}
Grant = Callable[[str, str], bool]


class DiagramRefusalError(Exception):
    """Only a stable response code crosses the gateway."""

    def __init__(self, status: int):
        self.status = status
        super().__init__("Diagram request refused")


@lru_cache(maxsize=1)
def resources() -> dict[str, Any]:
    folder = ROOT / "resources"
    if not folder.is_dir():
        folder = ROOT.parents[3] / "tests/shared_diagrams/resources"
    raw = (folder / "diagrams.json.gz").read_bytes()
    manifest = json.loads((folder / "manifest.json").read_text())
    if hashlib.sha256(raw).hexdigest() != manifest["sha256"]:
        raise RuntimeError("Invalid diagram fixture")
    payload: dict[str, Any] = json.loads(gzip.decompress(raw))
    return payload


@meta(description="Read a permitted fragment from an installed snapshot")
class FixtureController(BaseController):
    def __init__(self, allowed: Grant | None = None) -> None:
        self.allowed = allowed or (lambda _user, _revision: True)

    @classmethod
    def get_wrapper_class(cls) -> None:
        return None

    @property
    def points(self) -> dict[str, str]:
        result: dict[str, str] = resources()["points"]
        return result

    def point(self, user: str, at: str | None) -> str:
        if at is not None:
            try:
                datetime.strptime(at, "%Y-%m-%dT%H:%M:%S.%fZ")
            except ValueError as error:
                raise DiagramRefusalError(422) from error
            if at < self.points["A"]:
                raise DiagramRefusalError(404)
        revision = "A" if at and at < self.points["B"] else "B"
        if not self.allowed(user, revision):
            raise DiagramRefusalError(403)
        return revision

    def resolve(self, user: str, at: str | None, against: str | None, mode: str, side: str) -> str:
        if mode == "one" and (against is not None or side != "b"):
            raise DiagramRefusalError(422)
        after = self.point(user, at)
        if mode == "one":
            return after
        before = self.point(user, against)
        return before + after

    def fragment(self, user: str, points: str, family: str, op: str, side: str, key: str) -> Any:
        if any(not self.allowed(user, p) for p in points):
            raise DiagramRefusalError(403)
        if family not in PERMITTED or op not in (PERMITTED[family] | COMMON):
            raise DiagramRefusalError(422)
        if op in PAIRED or side == "union":
            if len(points) != 2 or (side == "union" and op not in {"area", "overview"}):
                raise DiagramRefusalError(422)
            index = points
        else:
            index = points[0] if side == "a" else points[-1]
        group = resources()["reads"][index].get(op, {})
        if key not in group:
            raise DiagramRefusalError(404)
        return group[key]

    def readable(self, user: str, anchor: str, at: str | None, page: str) -> bool:
        try:
            point = self.point(user, at)
        except DiagramRefusalError:
            return False
        if len(anchor) != 67 or not anchor.startswith("d:"):
            return False
        region, identity = anchor[2:18], anchor[19:]
        index = resources()["anchors"]
        if anchor[18] != ":" or region not in index["regions"]:
            return False
        if page != "/" and PAGE_FAMILIES.get(page) != index["regions"][region][0]:
            return False
        entry = index["targets"].get(identity)
        return bool(entry and point in entry[0] and all(self.allowed(user, p) for p in entry[0]))
