"""Check the two publication contracts without importing the sender."""

import json
import sys
import tomllib
from copy import deepcopy
from pathlib import Path

from maxitor_plugin_sdk.events.contract_changes import project_payload
from maxitor_plugin_sdk.events.projection import project
from maxitor_plugin_sdk.events.release import Release
from maxitor_plugin_sdk.events.subscription import check_subscriptions, select_input
from notes_observer.app import VERSIONS, Renamed, contract, release

path = Path(__file__).resolve().parents[5] / "maxitor-plugin-template/graph.json"
version = tomllib.loads(path.with_name("pyproject.toml").read_text())["project"]["version"]
notes = project(json.loads(path.read_bytes()), version)
writer = notes["producer"]
event = writer + ":ItemRenamedEvent"
future = deepcopy(notes)
future["version"] = "0.20.0"
for collection in ("catalog", "events"):
    future[collection][event]["payload"]["properties"]["revision"] = {"type": "integer"}
releases = (Release.of(notes, "a" * 64), Release.of(future, "b" * 64))
data = {"item_id": "7", "old_title": "Payments", "new_title": "Billing", "revision": 8}
for variant in VERSIONS:
    passport = release(variant)
    receivers = contract(variant)["receivers"]
    check_subscriptions(passport, receivers, releases)
    rules = passport["events"]["receives"]
    choice = select_input(rules, writer, "ItemRenamedEvent", "business", "info")
    if variant == "drop":
        assert choice is None
        continue
    mixed = variant in ("mixed", "reverse")
    assert choice == ("/events/item-renamed", "any" if mixed else "named")
    if mixed:
        assert len(rules) == 2 and len(receivers) == 1
    actual = project_payload(data, future["events"][event]["payload"], None if mixed else Renamed.model_json_schema())
    assert actual == data if mixed else actual == {k: v for k, v in data.items() if k != "revision"}
assert not any(module.startswith("maxitor_notes") for module in sys.modules)
print(json.dumps(sorted(VERSIONS)))
