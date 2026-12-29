"""Run every required removal case against the private packaged host. Reject incomplete evidence."""

import asyncio
import json
import os
import re
from contextlib import redirect_stdout
from datetime import UTC, datetime
from time import monotonic

from . import removal_isolation, removal_obligations, removal_recovery, removal_review

DRIVERS = {
    "review": (removal_review, "SC-002", "Only one current, authorized decision succeeds"),
    "obligations": (removal_obligations, "SC-003", "Live protections block removal and unrelated work survives"),
    "isolation": (removal_isolation, "SC-001, SC-004, SC-006", "Only the reviewed installation is emptied and a new identity starts clean"),
    "recovery": (removal_recovery, "SC-005", "One claim at a time, restart after each interruption and complete once"),
}


def verify_review(review):
    assert set(review) == {"authority", "connections", "failed"}
    assert all(review["authority"][key] is True for key in (
        "cancelled", "exact_name", "wrong_organization", "wrong_tab", "follow", "revocation", "disabled", "accepted_once",
    ))
    links = review["connections"]
    assert set(links["required"]) == {"installing", "enabled", "disabled", "removing", "awaiting_completion"}
    assert links["both_mandatory_named"] and links["optional_connections_lost"] == links["independent_records"] == 2
    assert links["fresh_decision_required"] and links["new_obligation"] == "reference_in_use"
    assert review["failed"] == {
        "installing": "needed_by", "failed": "review_available", "replay": "stale_review", "drop": "history_only",
    }


def verify_obligations(obligations):
    assert set(obligations) == {"links", "sender", "recipients"}
    assert set(obligations["links"]) >= {"owner", "consumer", "release pending", "settled", "independent calendar", "held", "hidden"}
    assert obligations["sender"] == {"behind_head": 1, "awaiting_acknowledgement": 1, "saved": 2}
    recipients = obligations["recipients"]
    assert recipients["new_approval"] and recipients["late_reply"] == "ignored"
    assert recipients["observer_closed"] == recipients["journal_closed"] == 2


def verify_isolation(isolated):
    assert isolated["identical_sources"] > 0 and isolated["ambiguous"] == "storage_unverified"
    assert len(isolated["before"]) == len(isolated["after"]) == 2
    assert all(any(row.values()) for row in isolated["before"]) and all(not any(row.values()) for row in isolated["after"])
    assert isolated["backup_unchanged"] and isolated["external_batches"] == 0
    assert isolated["fresh_installation"] and isolated["stale_confirmation"] == 409
    assert isolated["matching_keys"] == 2501 and isolated["confirmation"] == {"state": "removing"}
    assert isolated["batches"] and set(isolated["plans"]) == {"lookup", "count", "history", "foreign_key"}


def verify_recovery(recovered):
    assert recovered["interruptions"] == ["before_batch", "within_batch", "before_finish"]
    assert set(recovered["restarts"]) == {"core", "installer", "postgres"}
    assert [r["outcome"] for r in recovered["claim_results"]] == ["busy", "removed"]
    assert recovered["requester_preserved"] and recovered["count_failure"] == "unknown"
    assert recovered["lost_reply"] == "committed" and recovered["changed_layout"] == "held"
    assert recovered["late_finalizer"] == "stale" and recovered["actual"] == [
        "RemovePluginAction", "RemovalPickup", "RemovalTakeover", "RemovalTakeover", "RemovalTakeover", "CompletePluginRemovalAction",
    ]
    assert recovered["batches"] and not any(recovered["after"].values())


def verify(report):
    """Report only a complete successful run. No skipped case can stand in for observed behavior."""
    assert set(report) == set(DRIVERS)
    rows = {name: result["actual"] for name, result in report.items()}
    verify_review(rows["review"])
    verify_obligations(rows["obligations"])
    verify_isolation(rows["isolation"])
    verify_recovery(rows["recovery"])
    text = json.dumps(report, allow_nan=False)
    if re.search(r"postgres(?:ql)?://|https?://|/tmp/|[0-9a-f]{32}|[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}", text, re.I):
        raise ValueError("The removal report must omit credentials, paths and private identifiers")


async def exercise(root, state):
    report = {}
    for name, (module, criteria, expected) in DRIVERS.items():
        started = datetime.now(UTC).isoformat()
        begin = monotonic()
        # The production console logger may contain fixture data. Retain only the explicit measurements.
        with open(os.devnull, "w") as private, redirect_stdout(private):
            actual = await module.check(root, state)
        elapsed = round(monotonic() - begin, 3)
        report[name] = dict(criteria=criteria, started=started, seconds=elapsed, expected=expected, actual=actual)
        print(f"Removal {name} completed in {elapsed}s", flush=True)
    verify(report)
    return report


def check(root, state):
    if not __debug__:
        raise RuntimeError("The removal exercise requires active assertions")
    return asyncio.run(exercise(root, state))
