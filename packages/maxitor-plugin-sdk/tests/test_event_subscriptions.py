"""Offline compatibility with all known releases and the exact exported POST inputs."""

from copy import deepcopy

import pytest
from maxitor_plugin_sdk.events.journal_event import JournalEvent
from maxitor_plugin_sdk.events.received_any_event import ReceivedAnyEvent
from maxitor_plugin_sdk.events.received_event import ReceivedEvent
from maxitor_plugin_sdk.events.release import Release
from maxitor_plugin_sdk.events.subscription import check_subscriptions, select_input
from pydantic import BaseModel, ConfigDict, TypeAdapter

NOTES = "io.github.bystrovmaxim.notes"
PATH = "/events/items"
RULE = {"from": NOTES, "receiver": PATH, "events": ["ItemAddedEvent"], "channels": ["business"], "levels": ["info"]}
WILD = {**RULE, "events": "any", "channels": "any", "levels": "any"}
PLUGIN = {
    "id": "acme.observer",
    "name": "observer",
    "version": "1.0.0",
    "requires": {"maxitor": ">=4,<5"},
    "dependencies": [{"id": NOTES, "version": ">=1,<=1.9"}, {"extension": "events", "version": ">=1,<2"}],
}


OPTIONAL = {
    "passport": 6,
    "dependencies": [PLUGIN["dependencies"][0] | {"optional": True, "name": "writer"}, PLUGIN["dependencies"][1]],
}


class Item(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    title: str


NAMED = ReceivedEvent[Item]
BOTH = NAMED | ReceivedAnyEvent


def release(version="1.1", name="ItemAddedEvent", pairs=(("business", "info"), ("security", "warning")), payload=None):
    key = f"{NOTES}:{name}"
    event = {
        "qualified_name": key,
        "organization": "address",
        "payload": payload or Item.model_json_schema(),
        "pairs": [{"channel": c, "level": level} for c, level in pairs],
    }
    return Release.of(
        {"producer": NOTES, "version": version, "events": {key: event} if pairs else {}}, "a" * 64, short_name="writer"
    )


def receiver(model, path=PATH, plugin="observer"):
    return {
        "path": path,
        "route": "/p/" + plugin + "/api/{organization}" + path,
        "action": "observer.ConsumeAction" + path.split("/")[-1],
        "roles": ["maxitor_plugin_sdk.events.events_role.EventsRole"],
        "envelope": TypeAdapter(model).json_schema(),
    }


def check(rules=(RULE,), model=NAMED, writers=None, change=None, **plugin):
    bindings = {rule["receiver"]: {**receiver(model, rule["receiver"]), **(change or {})} for rule in rules}
    subscriber = {**PLUGIN, **plugin, "events": {"receives": list(rules)}}
    return check_subscriptions(subscriber, bindings, (release(),) if writers is None else writers)


def test_release_snapshot_and_direct_identity():
    assert check() is None
    for args in (
        {"dependencies": []},
        {"writers": ()},
        {"writers": (release("2.0"),)},
        {"rules": [{**RULE, "from": "any"}]},
        {"rules": [{**RULE, "from": "acme.indirect"}]},
    ):
        with pytest.raises(ValueError, match=r"acme\.observer 1\.0\.0"):
            check(**args)


@pytest.mark.parametrize("rule,model", [(RULE, NAMED), (WILD, ReceivedAnyEvent)])
def test_format6_verifies_the_declared_optional_source_on_its_own_evidence(rule, model):
    required, extension = PLUGIN["dependencies"]
    assert check([rule], model, passport=6, dependencies=[required | {"optional": False}, extension]) is None
    assert check([rule], model, writers=(), **OPTIONAL) is None
    assert check([rule], model, writers=[release(pairs=())], **OPTIONAL) is None
    with pytest.raises(ValueError, match="direct dependency"):
        check([rule], model, passport=6, dependencies=[extension])


@pytest.mark.parametrize("key", ["events", "levels", "channels"])
def test_explicit_dimensions_on_each_endpoint(key):
    for v in ("1.0", "1.9"):
        with pytest.raises(ValueError, match=v):
            check(writers=[release(), release(v, pairs=())])
    with pytest.raises(ValueError, match=key):
        check([{**RULE, key: []}])
    with pytest.raises(ValueError):
        check([{**RULE, key: RULE[key] + [{"events": "OtherEvent", "channels": "security", "levels": "warning"}[key]]}])
    with pytest.raises(ValueError):
        check([{**RULE, "levels": ["warning"]}])


def test_wildcards_and_overlap_consider_future_matches_in_both_orders():
    assert check([WILD], ReceivedAnyEvent, [release(pairs=())]) is None
    assert check([{**RULE, "levels": "any", "channels": "any"}]) is None
    future = {**WILD, "receiver": "/events/other"}
    for rules in ([WILD, future], [future, WILD]):
        with pytest.raises(ValueError, match="overlap"):
            check(rules, ReceivedAnyEvent, [release(pairs=())])
    for rules in ([RULE, WILD], [WILD, RULE]):
        assert check(rules, BOTH) is None
        for model in (NAMED, ReceivedAnyEvent):
            with pytest.raises(ValueError, match="envelope"):
                check(rules, model)
        assert select_input(rules, NOTES, "ItemAddedEvent", "business", "info") == (PATH, "any")
        misses = [{**WILD, "levels": ["warning"]}, {**RULE, "channels": "any"}]
        assert select_input(misses, NOTES, "ItemAddedEvent", "business", "info") == (PATH, "named")
        assert select_input(misses, NOTES, "ItemAddedEvent", "business", "critical") is None


@pytest.mark.parametrize(
    "change",
    [
        {"roles": []},
        {"roles": ["UserRole"]},
        {"route": "/wrong"},
        {"path": "/wrong"},
        {"action": ""},
        {"envelope": {}},
        {"envelope": JournalEvent.model_json_schema()},
    ],
)
def test_exact_receiver(change):
    with pytest.raises(ValueError):
        check(change=change)
    with pytest.raises(ValueError):
        check_subscriptions({**PLUGIN, "events": {"receives": [RULE]}}, {}, (release(),))


def test_typed_receiver_only_allows_compatible_additions():
    schema = deepcopy(Item.model_json_schema())
    schema["properties"]["extra_field"] = {"type": "string"}
    assert check(writers=[release(payload=schema)]) is None
    schema["properties"]["title"] = {"type": "number"}
    with pytest.raises(ValueError, match="envelope"):
        check(writers=[release(payload=schema)])


def test_journal_is_reserved_and_needs_no_notes_dependency():
    path = "/events/organization"
    binding = {path: receiver(JournalEvent, path, "event_log")}
    passport = {
        **PLUGIN,
        "id": "io.github.bystrovmaxim.event-log",
        "name": "event_log",
        "dependencies": PLUGIN["dependencies"][1:],
        "events": {"journal": {"receiver": path, "scope": "organization"}},
    }
    dist = "maxitor-plugin-event-log"
    check_subscriptions(passport, binding, (), distribution=dist)
    for modified in (
        {"id": "acme.other"},
        {"approved": True},
        {"events": {**passport["events"], "receives": [RULE]}},
        {"events": {"journal": {"receiver": path, "scope": "global"}}},
    ):
        with pytest.raises(ValueError):
            check_subscriptions({**passport, **modified}, binding, (), distribution=dist)
    for wrong in ({**binding[path], "roles": ["AdminRole"]}, receiver(ReceivedAnyEvent, path, "event_log")):
        with pytest.raises(ValueError):
            check_subscriptions(passport, {path: wrong}, (), distribution=dist)
    with pytest.raises(ValueError):
        check_subscriptions(passport, binding, (), distribution="acme")
