"""Private Linux entry point for the installer, the web server and the supervised worker."""

import asyncio
import hashlib
import json
import os
import signal
import subprocess
import sys
from pathlib import Path
from uuid import uuid4

from extension_host import runner
from extension_host.system import (
    CORE,
    GROUP,
    INSTALLER,
    LINK,
    LOCK,
    ROOT,
    change,
    command,
    credentials,
    inventory,
    rows,
    user,
    value,
)
from maxitor_plugin_sdk.extensions.lock import read_lock

from .supervisor import supervise

URL = "http://127.0.0.1:8765"
LOG = ROOT / "web.log"
MAIL = ROOT / "mail"
ROLES = {"installer": "setup", "runner": "runner", "web": "web", "worker": "worker"}


def initialize():
    runner.init()
    MAIL.mkdir(mode=0o700)
    os.chown(MAIL, CORE, GROUP)
    for role, key in ROLES.items():
        path = ROOT / (role + ".key")
        path.write_text(credentials()[key])
        path.chmod(0o600)
        os.chown(path, INSTALLER if role == "installer" else CORE, GROUP)
    account = uuid4()
    change(
        """INSERT INTO platform.account VALUES
           ($1,'Operator','operator@example.invalid',1,now(),'127.0.0.1',now(),NULL)""",
        account,
    )
    for pos, name in enumerate(("Atlas", "Birch"), 1):
        change(
            """INSERT INTO organization.organization (id,name,code,created_by,created_at,who_may_invite)
               VALUES ($1,$2,$3,$4,now(),'administrators')""",
            f"00000000-0000-4000-8000-{pos:012d}",
            name,
            name.lower(),
            account,
        )


def setup():
    if LINK.exists() or inventory():
        raise ValueError("Refusing to overwrite an existing installation")
    command(["maxitor", "setup", "--profile", ROOT / "events.yaml"], env=runner.installer_env())
    (item,) = read_lock(LOCK.read_bytes()).extensions
    assert item.id == "events" and not inventory()
    print("Prepared events", item.version)


def worker_pid():
    for path in Path("/proc").glob("[0-9]*/cmdline"):
        try:
            cmd = path.read_bytes().split(b"\0")
            if cmd[-3:] == [b"worker", b"events", b""] and path.stat().st_uid == CORE:
                return int(path.parent.name)
        except (OSError, ValueError):
            continue
    return None


def active():
    try:
        return runner.passport()["version"] == runner.VERSION and worker_pid() and len(inventory()) == 1
    except OSError:
        return False


def start():
    if active() or not LINK.exists():
        raise ValueError("Expected a prepared installation without a running service")
    env = runner.environment() | {
        "MAXITOR_EXTENSIONS_DIR": str(LINK),
        "MAXITOR_MAIL_OUTBOX": str(MAIL),
        "MAXITOR_EVENTS_CORE_URL": URL,
        "MAXITOR_EVENTS_WEB_KEY_FILE": str(ROOT / "web.key"),
    }
    for role, key in ROLES.items():
        if role != "web":
            env[f"MAXITOR_EVENTS_{role.upper()}_KEY_SHA256"] = hashlib.sha256(credentials()[key].encode()).hexdigest()
    with LOG.open("w") as output:
        child = subprocess.Popen(
            ["maxitor-core", "serve", "--host", "0.0.0.0", "--port", "8765"],
            env=env,
            stdout=output,
            stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL,
            **user(CORE),
        )
        runner.ready(child, 8765, LOG)
        assert inventory()[0][0] == "events"
        supervisor = subprocess.Popen(
            [sys.executable, "-m", "events_host.runtime", "worker"],
            env={"PYTHONPATH": "/harness"},
            stdout=output,
            stderr=subprocess.STDOUT,
            **user(CORE),
        )
        try:
            child.wait()
        finally:
            supervisor.terminate()
            supervisor.wait()


def worker():
    settings = {
        "MAXITOR_EXTENSIONS_DIR": str(LINK),
        "MAXITOR_EVENTS_WORKER_KEY_FILE": str(ROOT / "worker.key"),
        "MAXITOR_EVENTS_CORE_URL": URL,
        "MAXITOR_EVENTS_DATABASE_URL": "postgresql://127.0.0.1:5432/maxitor",
    }
    asyncio.run(supervise("/usr/local/bin/maxitor-core", settings, asyncio.Event()))


def restart():
    import time

    before = worker_pid()
    assert before
    from maxitor_plugin_sdk.events.identity import identity

    message, _ = identity()
    queue = uuid4()
    os.kill(before, signal.SIGSTOP)
    try:
        change("INSERT INTO ext_events.event_acceptances VALUES ($1,'core',now(),NULL)", message)
        change(
            """INSERT INTO ext_events.event_queues VALUES
                ($1,$2,'00000000-0000-4000-8000-000000000001',2,now(),NULL)""",
            queue,
            "io.test.retired-" + queue.hex,
        )
        change("INSERT INTO ext_events.event_queue_heads VALUES ($1,$2,1,now(),NULL)", uuid4(), queue)
        change(
            """INSERT INTO ext_events.event_deliveries VALUES
            ($1,current_date,$2,$3,1,now(),'4.23.0','InvitationAcceptedEvent','business','info',now(),
             '/events/input','named','{}',NULL,0,now(),NULL,NULL,NULL,now(),NULL)""",
            uuid4(),
            message,
            queue,
        )
        assert value("SELECT attempts FROM ext_events.event_deliveries WHERE event_acceptance_id=$1", message) == 0
    finally:
        os.kill(before, signal.SIGKILL)
    for _ in range(60):
        assert runner.passport()["version"] == runner.VERSION
        current = worker_pid()
        if current and current != before:
            time.sleep(1)
            assert current == worker_pid()
            processed = rows(
                "SELECT attempts,resolution_code FROM ext_events.event_deliveries WHERE event_acceptance_id=$1", message
            )
            if processed == [[0, None]]:
                continue
            print(json.dumps(dict(original=before, replacement=current, web=200, id=message, decision=processed[0])))
            return
        time.sleep(0.1)
    raise TimeoutError("Missing replacement worker")


if __name__ == "__main__":
    from .review import upgrade, verify

    {
        "upgrade": upgrade,
        "admission": verify,
        "init": initialize,
        "setup": setup,
        "start": start,
        "worker": worker,
        "restart": restart,
        "status": lambda: print("ready" if active() else "waiting"),
    }[sys.argv[1]]()
