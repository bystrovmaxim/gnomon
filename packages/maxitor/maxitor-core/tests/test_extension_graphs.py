"""The service and extension exporters run independently and must not copy the private host."""

import json
import os
import subprocess
import sys
import tomllib

from tests.extension_host.build_probe import ROOT

# Setup and the live marketplace use the same nested compatibility and queue review.
SHARED_REVIEW = {
    "ExtensionStorage", "CoreExtensionRole", "CheckEventInventoryAction", "ApplyEventPeriodsAction",
    "CheckPendingEventsAction", "PlanEventChangeAction", "ResolveEventSubscriptionsAction", "EventAuthorityRole",
}
EXPECTED = {
    "maxitor": SHARED_REVIEW | {"ExtensionMigrationsStorage", "ReportExtensionRefusalAction", "ReconcileEventPeriodsAction"},
    "plugin-installer": SHARED_REVIEW | {
        "SetupAction",
        "SetupController",
        "InstallerRole",
        "ControlledHandoverAction",
        "HandoverController",
    },
    "maxitor-extension-events": {
        "EventsStorage",
        "EventsStorageWrapper",
        "AllocateEventPositionsAction",
        "SettleDeliveryAction",
        "AcceptEventsAction",
        "InspectEventsAction",
        "ProjectJournalEventAction",
        "RouteEventAction",
        "DeliverEventsAction",
        "MaintainPartitionsAction",
        "SkipEventAction",
        "ReconcileEligibilityAction",
        "InspectPendingAction",
        "InspectDeliveryStatusAction",
        "ReportWriterStatusAction",
        "ReceiverGateway",
    },
    "maxitor-extension-probe": {"ObservationStorage", "RecordObservationAction"},
}


def test_graph_owners(tmp_path):
    commands = tomllib.loads((ROOT / "graph-builder.toml").read_text())["graph"]
    for graph in commands:
        name = graph["name"]
        if name not in EXPECTED:
            continue
        probe = name == "maxitor-extension-probe"
        events = name == "maxitor-extension-events"
        environment = dict(
            os.environ,
            PYTHONPATH=str(ROOT / "packages" / name / "src") if probe or events else "",
            MAXITOR_PROBE_KEY="never-export-private",
            MAXITOR_PROBE_LABEL="never-export-label",
        )
        module = graph["build"].split(" -m ")[1]
        raw = subprocess.check_output([sys.executable, "-m", module], env=environment, cwd=tmp_path)
        nodes = json.loads(raw)["nodes"]
        owners = {n["id"].split(".")[-1] for n in nodes if n["type"] in ("Role", "Resource", "Action")}
        relevant = set.union(*EXPECTED.values())
        if name == "maxitor":
            # The combined core graph also owns the installer role used by marketplace actions.
            relevant.remove("InstallerRole")
        assert owners & relevant == EXPECTED[name]
        assert b"never-export-" not in raw and b"extensions.stand" not in raw and b"PrivateReadAction" not in raw
        if events:
            assert owners == EXPECTED[name] | {"GuestRole", "AnyRole"}
            assert not any(n["id"].startswith("maxitor.") and not n["id"].startswith("maxitor.core.extension_api.") for n in nodes)
        else:
            assert b"maxitor_events." not in raw
        if probe:
            assert not any(n["id"].startswith("maxitor.") for n in nodes)
            assert owners == EXPECTED[name] | {"GuestRole", "AnyRole"}
            assert {n["id"].split(":")[-1] for n in nodes if n["type"] == "RequiredContext"} == {
                "env.MAXITOR_PROBE_LABEL",
                "env.MAXITOR_PROBE_KEY",
            }
        else:
            assert b"maxitor_probe." not in raw and b"MAXITOR_PROBE_" not in raw
    assert set(EXPECTED) <= {g["name"] for g in commands}
