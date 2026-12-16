"""Keep the current SQLAlchemy snapshot, packaged SQL and declared entity aligned."""

from pathlib import Path
from runpy import run_path


def test_queue_schema_and_entity(packaged, monkeypatch):
    from maxitor_events.datamodel.events.event_submission import EventSubmissionCoreEntity

    schema = Path(__file__).resolve().parents[1] / "schema"
    monkeypatch.syspath_prepend(schema)
    build = run_path(str(schema / "build.py"))
    table = build["event_submissions"]
    assert table.schema == "ext_events"
    fields = EventSubmissionCoreEntity.model_fields
    assert {col.name: col.comment for col in table.c} == {name: field.description for name, field in fields.items()}
    assert {col.name for col in table.c if col.nullable} == {"record", "reason", "updated_at"}
    assert (packaged / "migrations/0001_event_submissions.sql").read_text() == build["compile_schema"]()
