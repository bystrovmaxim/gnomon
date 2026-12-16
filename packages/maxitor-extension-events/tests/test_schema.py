"""Keep the current SQLAlchemy snapshot, packaged SQL and declared entity aligned."""

from importlib import import_module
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
    assert (packaged / "migrations/0002_events.sql").read_text() == build["routing_schema"]()
    assert (packaged / "migrations/0003_writer_health.sql").read_text() == build["health_schema"]()
    for dictionary, codes in build["DICTIONARIES"].items():
        name = dictionary.name.removesuffix("_codes")
        module = import_module("maxitor_events.datamodel.events." + name + "_enum_entity")
        entity = getattr(module, name.title() + "EnumEntity")
        for code in codes:
            assert getattr(entity, code.upper()).code == code
    for target in build["TABLES"]:
        name = target.name.removesuffix("s")
        if name.endswith("deliverie"):
            name = "event_delivery"
        if name.endswith("statuse"):
            name = "event_writer_status"
        module = import_module("maxitor_events.datamodel.events." + name)
        entity = getattr(module, name.title().replace("_", "") + "CoreEntity")
        descriptions = {name: field.description for name, field in entity.model_fields.items()}
        assert {col.name.removesuffix("_id").removesuffix("_code") if col.foreign_keys else col.name: col.comment for col in target.c} == descriptions
