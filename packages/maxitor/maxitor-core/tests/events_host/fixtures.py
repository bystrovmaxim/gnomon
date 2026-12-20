"""Load the shared stand from the extension tests without importing an extension checkout."""

import sys
from pathlib import Path

test_root = Path(__file__).resolve().parents[4] / "maxitor-extension-events/tests"
sys.path.insert(0, str(test_root))
try:
    from event_package import packaged as packaged
    from events_host import BIRCH, ORG, SERVICE, VERSION, WRITER, service
    from events_host import database as database
    from fixtures_events import BEGIN, Message, grant, install, observer, offered, period, publish, subscribe
    from worker_fixture import Worker, queued
finally:
    sys.path.remove(str(test_root))

__all__ = [
    "BEGIN",
    "BIRCH",
    "ORG",
    "SERVICE",
    "VERSION",
    "WRITER",
    "Message",
    "Worker",
    "database",
    "grant",
    "install",
    "observer",
    "offered",
    "packaged",
    "period",
    "publish",
    "queued",
    "service",
    "subscribe",
]
