"""Keep the current SQLAlchemy snapshot, packaged SQL and declared entity aligned."""

from hashlib import sha256
from importlib import import_module
from pathlib import Path
from runpy import run_path


def test_previously_applied_migration_bytes_are_immutable(packaged):
    expected = {
        "0001_event_submissions.sql": "fa446e75feafb203faca66cab5d7844f813f325c6290688e9b3a79e840e231bd",
        "0002_events.sql": "4e8e9d62a4d0326dd666c5c3f8d22c72e530ab0d577b0859efb0da74a202c93b",
        "0003_writer_health.sql": "f9a851504522da794802676a418e93739e9de12fbba363b7a6e75ffd1dd477e4",
    }
    for name, digest in expected.items():
        assert sha256((packaged / "migrations" / name).read_bytes()).hexdigest() == digest


def _assert_packaged_migrations(packaged, build):
    assert (packaged / "migrations/0001_event_submissions.sql").read_text() == build["compile_schema"]()
    assert (packaged / "migrations/0002_events.sql").read_text() == build["routing_schema"]()
    assert (packaged / "migrations/0003_writer_health.sql").read_text() == build["health_schema"]()
    assert (packaged / "migrations/0004_optional_event_periods.sql").read_text() == build["period_schema"]()


def _assert_delivery_contract(build):
    from maxitor_events.datamodel.events.event_delivery import EventDeliveryCoreEntity
    from maxitor_events.datamodel.events.event_delivery_core_entity import EventDeliveryCoreEntity as CurrentDelivery
    from maxitor_events.datamodel.events.resolution_enum_entity import ResolutionEnumEntity

    assert CurrentDelivery is EventDeliveryCoreEntity
    assert ResolutionEnumEntity.REVOKED.display_name == "Access revoked"
    assert build["RESOLUTIONS"] == ("delivered", "skipped", "ineligible", "revoked")
    delivery = build["event_deliveries"]
    for name in ("optional_period_id", "attempt_id", "last_failed_delivery_at"):
        assert delivery.c[name].nullable and not delivery.c[name].foreign_keys
        assert not CurrentDelivery.model_fields[name].is_required()


def _assert_entity_descriptions(build):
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
        assert {
            col.name.removesuffix("_id").removesuffix("_code") if col.foreign_keys else col.name: col.comment
            for col in target.c
        } == descriptions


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
    _assert_packaged_migrations(packaged, build)
    _assert_delivery_contract(build)
    _assert_entity_descriptions(build)
