"""Exercise the administrator's preview and its guarded recheck with no navigation or event effects."""

import json
from uuid import uuid4

import pytest

from tests.optional_fixture import pair, selected
from tests.test_plugins_marketplace import _bound, _preview


def _references(optional, target="item"):
    site = pair()
    tables = site.plugins.tables
    tables["plugin_node"].clear()
    if not optional:
        edge = tables["plugin_optional_dependencies"].pop()
        del edge["provider_name"]
        tables["plugin_dependency"].append(edge)
    owner = site.plugins._version_of(selected(site, "catalog")["plugin_version_id"])
    consumer = site.plugins._version_of(selected(site, "board")["plugin_version_id"])
    owner["reference_targets"] = json.dumps([dict(id=str(uuid4()), target_type=target, contract_version=1)])
    use = dict(
        id=str(uuid4()),
        owner_passport_id="org.catalog",
        target_type="item",
        source_type="card",
        relation="attachment",
        contract_version=1,
    )
    consumer["reference_uses"] = json.dumps([use])
    return site


def _enable(site, tab, name, proof):
    return site.client.post(
        "/api/v1/plugins/enable",
        headers=tab,
        json=dict(code="atlas", passport_id="org." + name, review=proof),
    )


@pytest.mark.parametrize("optional", [False, True])
@pytest.mark.parametrize("candidate,peer", [("board", "catalog"), ("catalog", "board")])
def test_preview_and_confirmation_agree_on_incompatible_reference_in_both_directions(optional, candidate, peer):
    site = _references(optional, target="other")
    row = selected(site, candidate)
    row["state"] = "disabled"
    tab = _bound(site)
    response = _preview(site, tab, plugin="org." + candidate, operation="enable")
    assert response.is_success, response.text
    plan = response.json()
    assert row["state"] == "disabled"
    assert plan["reference_uses"] == [
        dict(
            consumer="org.board",
            owner="org.catalog",
            target="item",
            source="card",
            relation="attachment",
            optional=optional,
            reason="incompatible",
        )
    ]
    assert plan["blocked"] == ([] if optional else ["org." + peer])
    assert bool(plan["review"]) is optional
    confirmed = _enable(site, tab, candidate, plan["review"] or "a" * 64)
    if optional:
        assert confirmed.is_success, confirmed.text
        assert row["state"] == "enabled"
    else:
        assert confirmed.status_code == 409 and confirmed.json()["error"] == "dependency_disabled"
        assert row["state"] == "disabled"


@pytest.mark.parametrize("optional", [False, True])
@pytest.mark.parametrize("state,reason", [("removed", "missing"), ("disabled", "disabled")])
def test_preview_retains_the_direct_reason_for_an_unavailable_owner(optional, state, reason):
    site = _references(optional)
    selected(site, "catalog")["state"] = state
    selected(site, "board")["state"] = "disabled"
    plan = _preview(site, _bound(site), plugin="org.board", operation="enable").json()
    assert [use["reason"] for use in plan["reference_uses"]] == [reason]
    assert plan["blocked"] == ([] if optional else ["org.catalog"])
    assert bool(plan["review"]) is optional


@pytest.mark.parametrize("change", ["relation", "release", "approval", "administrator"])
def test_confirmation_rechecks_reference_evidence_and_authority_before_enabling(change):
    site = _references(optional=change == "approval")
    board = selected(site, "board")
    catalog = selected(site, "catalog")
    board["state"] = "disabled"
    tab = _bound(site)
    plan = _preview(site, tab, plugin="org.board", operation="enable").json()
    proof = plan["review"]
    assert proof and not plan["blocked"]
    owner = site.plugins._version_of(catalog["plugin_version_id"])
    if change == "relation":
        consumer = site.plugins._version_of(board["plugin_version_id"])
        (use,) = json.loads(consumer["reference_uses"])
        consumer["reference_uses"] = json.dumps([dict(use, relation="citation")])
    elif change == "release":
        replacement = dict(owner, id=str(uuid4()), version="1.1.0", sha256="b" * 64)
        site.plugins.tables["plugin_version"].append(replacement)
        catalog["plugin_version_id"] = replacement["id"]
    elif change == "approval":
        owner["protected"] = True
    else:
        for user in site.storage.tables['"user"']:
            if user["organization_id"] == board["organization_id"]:
                user["is_admin"] = False
    attempt = _enable(site, tab, "board", proof)
    assert board["state"] == "disabled"
    if change == "administrator":
        assert attempt.status_code == 404
        assert _preview(site, tab, plugin="org.board", operation="enable").status_code == 404
        return
    assert attempt.status_code == 409 and attempt.json()["error"] == "stale_review"
    fresh = _preview(site, tab, plugin="org.board", operation="enable").json()
    assert fresh["review"] and fresh["review"] != proof
    (use,) = fresh["reference_uses"]
    assert use["reason"] == ("approval" if change == "approval" else "connected")
    assert use["relation"] == ("citation" if change == "relation" else "attachment")
    assert _enable(site, tab, "board", fresh["review"]).is_success
