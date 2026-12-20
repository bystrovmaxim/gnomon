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
    return Release.of({"producer": NOTES, "version": version, "events": {key: event} if pairs else {}}, "a" * 64, short_name="writer")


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


def optional_reviews(rules, writers, model=NAMED):
    from maxitor_plugin_sdk.events.subscription import review_subscriptions

    passport = {**PLUGIN, **OPTIONAL, "events": {"receives": rules}}
    bindings = {rule["receiver"]: receiver(model, rule["receiver"]) for rule in rules}
    return review_subscriptions(passport, bindings, writers)


def test_optional_rules_and_indivisible_list_keep_exact_release_evidence():
    from dataclasses import FrozenInstanceError

    rename = {**RULE, "events": ["ItemRenamedEvent"], "receiver": "/events/rename"}
    grouped = {**RULE, "events": RULE["events"] + rename["events"]}
    first = release()
    second = release("1.2", "ItemRenamedEvent")
    later = second.contract
    later["events"].update(first.contract["events"])
    both = Release.of(later, "b" * 64, short_name="writer")
    for rules in ([RULE, rename], [rename, RULE]):
        pending = optional_reviews(rules, ())
        assert [(r.ordinal, r.status, r.matches) for r in pending] == [(0, "pending", ()), (1, "pending", ())]
        result = optional_reviews(rules, [first, both])
        assert len(result) == 4
        for item in result:
            assert item.writer == NOTES and item.receiver == rules[item.ordinal]["receiver"]
            assert item.digest == (first.digest if item.version == first.version else both.digest)
            assert bool(item.matches) == (item.status == "compatible")
        assert sum(r.status == "compatible" for r in result) == 3
        with pytest.raises(FrozenInstanceError):
            result[0].reason = "changed"
    for version in (first, second):
        blocked, = optional_reviews([grouped], [version])
        assert blocked.status == "incompatible" and not blocked.matches
        assert ("ItemRenamedEvent" if version == first else "ItemAddedEvent") in blocked.reason
    complete, = optional_reviews([grouped], [both])
    assert complete.matches == (("ItemAddedEvent", "business", "info"), ("ItemRenamedEvent", "business", "info"))


def test_optional_declarations_are_checked_before_source_lookup():
    for change in ({"roles": ["other"]}, {"route": "/wrong"}, {"envelope": {}}, {"action": ""}):
        with pytest.raises(ValueError):
            check(writers=[], change=change, **OPTIONAL)
    for model in (ReceivedAnyEvent, BOTH, ReceivedEvent[BaseModel], JournalEvent):
        with pytest.raises(ValueError, match="envelope"):
            check(writers=[], model=model, **OPTIONAL)
    for key, bad in (("events", []), ("channels", "business"), ("levels", ["bogus"])):
        with pytest.raises(ValueError, match=key):
            check([RULE | {key: bad}], writers=[], **OPTIONAL)
    other = {**WILD, "receiver": "/events/other"}
    for rules in ([RULE, other], [other, RULE]):
        with pytest.raises(ValueError, match="overlap"):
            check(rules, BOTH, writers=[], **OPTIONAL)
    for rules in ([RULE, WILD], [WILD, RULE]):
        assert len(optional_reviews(rules, [], BOTH)) == 2
        assert select_input(rules, NOTES, "ItemAddedEvent", "business", "info") == (PATH, "any")


def test_optional_private_types_and_pairs_cannot_qualify_via_another_offer():
    hidden = release().contract
    hidden["events"][NOTES + ":ItemAddedEvent"]["pairs"] = []
    private = Release.of(hidden, "a" * 64, short_name="writer")
    for rule, source in (
        ({**RULE, "levels": "any", "channels": "any"}, private),
        ({**RULE, "levels": ["warning"]}, release()),
        (RULE, Release.of(release().contract, "c" * 64, short_name="different")),
        (RULE, release("2.0")),
    ):
        result, = optional_reviews([rule], [source])
        assert result.status == "incompatible" and result.reason and not result.matches


def test_deferred_named_union_is_validated_by_kind_and_by_public_payload():
    class Other(BaseModel):
        model_config = ConfigDict(extra="forbid")
        count: int

    model = NAMED | ReceivedEvent[Other]
    other = {**RULE, "events": ["CountedEvent"]}
    with pytest.raises(ValueError, match="undeclared envelope"):
        optional_reviews([RULE], [], model)
    pending = optional_reviews([RULE, other], [], model)
    assert len(pending) == 2
    compatible, missing = optional_reviews([RULE, other], [release()], model)
    assert compatible.status == "compatible" and missing.status == "incompatible"
    with pytest.raises(ValueError, match="undeclared envelope"):
        check([RULE], NAMED | ReceivedAnyEvent, writers=(), **OPTIONAL)
    with pytest.raises(ValueError, match="undeclared envelope"):
        check([RULE], model, writers=[release()])


def test_mixed_receiver_never_defers_the_required_writer():
    from maxitor_plugin_sdk.events.subscription import review_subscriptions

    class Quantity(BaseModel):
        model_config = ConfigDict(extra="forbid")
        count: int

    other = {"id": "org.stock.catalog", "name": "catalog", "optional": True, "version": ">=1"}
    inventory = RULE | {"from": other["id"], "events": ["CountedEvent"]}
    model = NAMED | ReceivedEvent[Quantity]
    for rules in ([RULE, inventory], [inventory, RULE]):
        passport = PLUGIN | {
            "passport": 6, "dependencies": [*PLUGIN["dependencies"], other], "events": {"receives": rules}
        }
        bindings = {PATH: receiver(model)}
        pending, = review_subscriptions(passport, bindings, (release(),))
        assert pending.status == "pending" and pending.ordinal == rules.index(inventory)
        with pytest.raises(ValueError, match="missing " + NOTES):
            review_subscriptions(passport, bindings, ())
        with pytest.raises(ValueError, match="incompatible envelope"):
            review_subscriptions(passport, bindings, (release(payload={"type": "object", "properties": {}}),))


def test_optional_pairs_cannot_be_assembled_from_two_releases():
    rule = RULE | {"channels": ["business", "security"]}
    releases = [release("1.1", pairs=(("business", "info"),)), release("1.2", pairs=(("security", "info"),))]
    for result in optional_reviews([rule], releases):
        assert result.status == "incompatible" and result.matches == () and "channels/levels" in result.reason


def test_later_local_defect_is_found_before_any_required_catalog_lookup():
    other = {"id": "org.stock.catalog", "name": "catalog", "optional": True, "version": ">=1"}
    inventory = RULE | {"from": other["id"], "receiver": "/events/inventory"}
    bindings = {PATH: receiver(NAMED), inventory["receiver"]: receiver(NAMED, inventory["receiver"]) | {"route": "/bad"}}
    for rules in ([RULE, inventory], [inventory, RULE]):
        passport = PLUGIN | {
            "passport": 6, "dependencies": [*PLUGIN["dependencies"], other], "events": {"receives": rules}
        }
        with pytest.raises(ValueError, match="wrong receiver route"):
            check_subscriptions(passport, bindings, ())
