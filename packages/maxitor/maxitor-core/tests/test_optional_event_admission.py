"""Review optional public contracts without granting unrelated access."""

import json
from datetime import UTC, datetime
from hashlib import sha256
from importlib.metadata import version

import pytest
from maxitor.core.plugins.core_keys import CoreKeysError, core_keys
from maxitor.core.plugins.wheel import read_wheel
from maxitor_plugin_sdk.checks import passport_problems
from maxitor_plugin_sdk.plugin_schema import parse_plugin_schema

from tests.test_event_admission import FILE, WRITER, _observer, _registry, _review, writer
from tests.test_event_wheels import PATH
from tests.test_plugins_check import World


@pytest.mark.parametrize(
    ("case", "expected"),
    [
        ("empty", ["pending"]),
        ("single", ["compatible"]),
        ("two", ["compatible", "compatible"]),
        ("identity", ["incompatible"]),
        ("field", ["incompatible"]),
        ("local", []),
    ],
)
async def test_optional_inventory_matches_author_and_nested_marketplace(tmp_path, capsys, case, expected):
    import io
    from zipfile import ZipFile

    from maxitor.web.plugin_check import main

    releases = []
    rows = []
    for number in {"empty": (), "local": (), "two": ("0.4.0", "0.5.0")}.get(case, ("0.4.0",)):
        raw = writer(wire="integer" if case == "field" else "string", release=number)
        wheel = tmp_path / f"catalog-{number}.whl"
        wheel.write_bytes(raw)
        rows.append(_registry(raw, number))
        releases.append(dict(id=WRITER, version=number, wheel=wheel.name, sha256=rows[-1]["sha256"]))
    catalog = tmp_path / "catalog.json"
    catalog.write_text(json.dumps({"active": {"events": "1.4.0"}, "releases": releases}))
    data = _observer(optional=True, provider="other" if case == "identity" else "notes", invalid=case == "local")
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nname="observer"\nversion="0.4.0"\ndependencies=["maxitor-plugin-sdk>=2,<3"]\n'
    )
    with ZipFile(io.BytesIO(data)) as archive:
        for name in (FILE, PATH, "maxitor_notes/navigation.yaml"):
            file = tmp_path / "src" / name
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_bytes(archive.read(name))
    code = main([str(tmp_path), "--core", version("maxitor"), "--event-catalog", str(catalog)])
    output = capsys.readouterr().out
    world = World(tmp_path, data=data)
    world.connection.answer = lambda sql, args: rows if "AS declarations" in sql else world.answer(sql, args)
    decision = await world.run()
    if case == "local":
        assert code == 1 and decision == "rejected"
        assert "wrong receiver route" in output and "wrong receiver route" in str(world.updates("plugin_version"))
        return
    assert code == 0 and decision == "active", (output, world.updates("plugin_version"))
    assert any(q.startswith("INSERT INTO plugin_event_subscriptions ") for q in world.connection.queries())
    assert not any(q.startswith("INSERT INTO organization_plugin ") for q in world.connection.queries())
    result = await _review([*rows, _registry(data, "observer")], version_id="observer")
    assert [item.status for item in result.diagnostics] == expected
    for item in result.diagnostics:
        assert item.writer == WRITER and item.ordinal == 0 and item.receiver == "/events/created"
        assert item.message in output
    if case == "field":
        assert "fields.title" in output
    if case == "identity":
        assert "other" in output and "notes" in output


async def test_late_provider_can_be_listed_without_enabling_an_incompatible_optional_rule():
    from maxitor.core.errors import ConflictError

    observer = _registry(_observer(optional=True), "observer")
    data = writer(wire="integer")
    contents = read_wheel(data)
    result = await _review(
        [observer],
        candidate=json.dumps(contents.passport),
        contract=json.dumps(contents.contract),
        digest=sha256(data).hexdigest(),
        distribution=contents.dist_name,
    )
    (mismatch,) = result.diagnostics
    assert mismatch.status == "incompatible" and "fields.title" in mismatch.reason
    assert mismatch.digest == sha256(data).hexdigest() and not mismatch.matches
    source = _registry(data, "source")
    saved = json.loads(source["declarations"])
    saved["catalog"][0]["digest"] = "0" * 64
    source["declarations"] = json.dumps(saved)
    with pytest.raises(ConflictError) as failed:
        await _review([observer, source], version_id="observer")
    assert "payload schema digest mismatch" in failed.value.details["detail"]


def test_an_optional_edge_grants_neither_a_subscription_nor_a_cross_schema_key():
    edge = {"id": "org.catalog", "name": "catalog", "optional": True, "version": ">=1,<2"}
    rule = {"from": edge["id"], "receiver": "/events/item", "events": "any", "channels": "any", "levels": "any"}
    passport = {
        "passport": 6,
        "name": "board",
        "title": "Board",
        "description": "Read an item.",
        "id": "org.board",
        "version": "1.0.0",
        "sdk": 2,
        "requires": {"maxitor": ">=4.25,<5"},
        "backend": {"app": "board.app:create_app"},
        "frontend": {"source": "board/web", "navigation": "board/navigation.yaml"},
        "dependencies": [edge, {"extension": "events", "version": ">=1,<2"}],
    }
    assert not passport_problems(passport)
    assert "events" not in passport
    declared = {**passport, "events": {"receives": [rule]}}
    assert not passport_problems(declared)
    assert passport_problems({**declared, "dependencies": passport["dependencies"][1:]})
    from maxitor.core.plugins.event_registry import declaration_rows

    evidence = {"catalog": {}, "capture": False, "receivers": {rule["receiver"]: {}}}
    assert list(declaration_rows("version", passport, evidence, datetime.now(UTC))) == []
    assert [table for table, _ in declaration_rows("version", declared, evidence, datetime.now(UTC))] == [
        "plugin_event_subscriptions"
    ]
    schema = parse_plugin_schema("""schema: 1
tables:
  summary:
    description: Item reference.
    columns:
      item_id: {type: uuid, nullable: false, description: The item.}
""")
    with pytest.raises(CoreKeysError):
        core_keys(
            """foreign_keys:
  - from: {table: summary, columns: [organization_id, item_id]}
    to: {schema: catalog, table: item, columns: [organization_id, id]}
""",
            schema,
        )
