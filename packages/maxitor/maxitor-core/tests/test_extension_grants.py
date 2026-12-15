# packages/maxitor/maxitor-core/tests/test_extension_grants.py
"""One decision for all connections, independent of input order."""

from dataclasses import replace
from itertools import permutations

import pytest
from maxitor_plugin_sdk.extensions.catalog import Approvals, decide_grants

from tests.extension_host.contracts import PAIR, SOCKET, claim, target

APPROVED: Approvals = {"probe": {SOCKET: ["version"]}, "probe_peer": {SOCKET: {}}}


def test_zero_claims_and_omitted_socket() -> None:
    assert decide_grants(target(), [], {}) == {}
    silent = replace(claim(), sockets={})
    assert decide_grants(target(), [silent], APPROVED) == {"probe": {}}


def test_a_free_socket_still_checks_the_consumer() -> None:
    with pytest.raises(ValueError, match=r"outsider.*consumer.*probe-read"):
        decide_grants(target(), [claim("outsider")], {"outsider": {SOCKET: ["version"]}})


def test_duplicate_identity_does_not_merge_requests() -> None:
    for claims in permutations([claim(), claim(rights=())]):
        with pytest.raises(ValueError, match=r"duplicate.*probe"):
            decide_grants(target(), claims, APPROVED)


def test_connection_requires_explicit_approval_even_without_rights() -> None:
    absent: tuple[Approvals, ...] = ({}, {"probe": {}})
    for approvals in absent:
        with pytest.raises(ValueError, match=r"permission_denied.*probe.*probe-read"):
            decide_grants(target(), [claim(rights=())], approvals)
    assert decide_grants(target(), [claim(rights=())], {"probe": {SOCKET: {}}}) == {"probe": {SOCKET: frozenset()}}


def test_ineligible_range_socket_or_right_is_not_grantable() -> None:
    with pytest.raises(ValueError, match=r"requires maxitor"):
        decide_grants(target(), [claim(core="<4")], APPROVED)
    with pytest.raises(ValueError, match=r"unknown.*missing"):
        decide_grants(target(), [replace(claim(), sockets={"unknown": ()})], {"probe": {"unknown": {}}})
    with pytest.raises(ValueError, match=r"probe-read\.sdk.*unavailable"):
        decide_grants(target(), [claim(rights=("sdk",))], {"probe": {SOCKET: ["sdk"]}})


def test_new_release_cannot_silently_extend_an_approval() -> None:
    host = target(rights=("version", "sdk"))
    with pytest.raises(ValueError, match=r"permission_denied.*probe.*probe-read\.sdk"):
        decide_grants(host, [claim(rights=("version", "sdk"))], APPROVED)
    assert decide_grants(host, [claim()], {"probe": {SOCKET: ["version", "sdk"]}}) == {"probe": {SOCKET: {"version"}}}


def test_connection_only_claim_counts_in_both_orders() -> None:
    for claims in permutations([claim(), claim("probe_peer", ())]):
        with pytest.raises(ValueError) as refused:
            decide_grants(target(1, PAIR), claims, APPROVED)
        assert str(refused.value) == "capacity_exceeded: probe-read permits 1, requested by probe, probe_peer"
        assert decide_grants(target(2, PAIR), claims, APPROVED) == {
            "probe": {SOCKET: {"version"}},
            "probe_peer": {SOCKET: set()},
        }


def test_disjoint_grants_cannot_borrow_the_other_consumers_approval() -> None:
    host = target(2, PAIR, ("version", "sdk"))
    approvals = {"probe": {SOCKET: ["version"]}, "probe_peer": {SOCKET: ["sdk"]}}
    for claims in permutations([claim(), claim("probe_peer", ("sdk",))]):
        grants = decide_grants(host, claims, approvals)
        assert grants == {"probe": {SOCKET: {"version"}}, "probe_peer": {SOCKET: {"sdk"}}}
        approvals["probe"][SOCKET].append("sdk")
        assert grants["probe"][SOCKET] == {"version"}
        approvals["probe"][SOCKET].pop()
    with pytest.raises(ValueError, match=r"probe_peer.*probe-read\.version"):
        decide_grants(host, [claim(), claim("probe_peer")], approvals)


def test_shared_capacity_refuses_the_whole_set_in_stable_order() -> None:
    names = (*PAIR, "third")
    host = target(2, names)
    approvals: Approvals = {key: {SOCKET: {}} for key in names}
    for order in permutations(names):
        with pytest.raises(ValueError) as refused:
            decide_grants(host, [claim(key, ()) for key in order], approvals)
        assert str(refused.value) == "capacity_exceeded: probe-read permits 2, requested by probe, probe_peer, third"
