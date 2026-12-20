"""Optional contracts, exact release evidence and deferred verification."""

import pytest
from maxitor_plugin_sdk.events.journal_event import JournalEvent
from maxitor_plugin_sdk.events.received_any_event import ReceivedAnyEvent
from maxitor_plugin_sdk.events.received_event import ReceivedEvent
from maxitor_plugin_sdk.events.release import Release
from maxitor_plugin_sdk.events.subscription import check_subscriptions, select_input
from pydantic import BaseModel, ConfigDict

from tests.test_event_subscriptions import (
    BOTH,
    NAMED,
    NOTES,
    OPTIONAL,
    PATH,
    PLUGIN,
    RULE,
    WILD,
    check,
    receiver,
    release,
)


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
        (blocked,) = optional_reviews([grouped], [version])
        assert blocked.status == "incompatible" and not blocked.matches
        assert ("ItemRenamedEvent" if version == first else "ItemAddedEvent") in blocked.reason
    (complete,) = optional_reviews([grouped], [both])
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
        (result,) = optional_reviews([rule], [source])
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
            "passport": 6,
            "dependencies": [*PLUGIN["dependencies"], other],
            "events": {"receives": rules},
        }
        bindings = {PATH: receiver(model)}
        (pending,) = review_subscriptions(passport, bindings, (release(),))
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
    bindings = {
        PATH: receiver(NAMED),
        inventory["receiver"]: receiver(NAMED, inventory["receiver"]) | {"route": "/bad"},
    }
    for rules in ([RULE, inventory], [inventory, RULE]):
        passport = PLUGIN | {
            "passport": 6,
            "dependencies": [*PLUGIN["dependencies"], other],
            "events": {"receives": rules},
        }
        with pytest.raises(ValueError, match="wrong receiver route"):
            check_subscriptions(passport, bindings, ())
