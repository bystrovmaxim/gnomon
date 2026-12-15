"""Compare the isolated example with its current snapshot without a running host."""

import runpy
from pathlib import Path

from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import CreateTable

from tests.schema_parity import assert_parity

PROBE = Path(__file__).resolve().parents[3] / "maxitor-extension-probe"


def test_observations_match_the_stored_entity(monkeypatch):
    monkeypatch.syspath_prepend(str(PROBE / "src"))
    from maxitor_probe.datamodel.probe.observation import Observation

    table = runpy.run_path(str(PROBE / "schema/probe/observations.py"))["observations"]
    assert_parity(Observation, table)
    ddl = str(CreateTable(table).compile(dialect=postgresql.dialect()))
    assert "core_version TEXT NOT NULL" in ddl and "label TEXT" in ddl
    assert list(table.c.keys()) == ["id", "core_version", "label", "created_at", "updated_at"]
