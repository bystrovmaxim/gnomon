"""T089. Real private operations, guarded publication, crash recovery and competing starts."""

import json
import os
import subprocess
import sys
from contextlib import nullcontext

from . import runner as r
from .build_host import contents, pack
from .build_probe import digest
from .scenarios import INITIAL, UPDATE, changed, checkpoint, hidden, rejected, restore, select

BUNDLE = r.ROOT / "bundle"
MANIFEST = BUNDLE / "manifest.json"


def proof():
    # Compare inside the test process. Never expose password verifiers in assertions or output.
    rows = r.rows("""SELECT oid,rolpassword,to_regnamespace('ext_probe')::oid,
                    to_regclass('ext_probe.extension_migrations')::oid FROM pg_authid WHERE rolname='ext_probe'""")
    return rows


def crash(fault, name=INITIAL):
    return r.command(
        [sys.executable, "-m", "extension_host.faults", fault, r.ROOT / name],
        env={**r.installer_env(), "PYTHONPATH": "/harness"},
        code=86,
    )


def provisioning():
    restore()
    r.setup(INITIAL, reason="check host settings", fault="transaction")
    assert not proof() and not r.exists("ext_probe.extension_migrations")
    assert not r.value("SELECT to_regnamespace('ext_probe') IS NOT NULL")
    print("Failed after ledger creation. Role, schema and ledger all rolled back.")
    r.setup(INITIAL)
    r.start()
    restore()
    crash("before")
    prepared = proof()
    assert prepared and all(prepared[0]) and not r.ledger() and not r.selected()
    record = r.LINK.parent / ".prepared/probe.json"
    info = json.loads(r.clean(record.read_text()))
    assert record.stat().st_mode & 0o777 == 0o600
    origin = r.LINK.parent / "releases" / info["generation"] / info["settings"]
    r.settings(origin)
    for bad in (None, b"{}"):
        with changed(record, bad):
            r.setup(INITIAL, reason="no matching protected preparation record")
        assert proof() == prepared and not r.ledger()
    r.setup(INITIAL)
    r.check_selection(INITIAL, origin)
    assert proof() == prepared and not r.ledger() and not record.exists()
    print("Pre-publication retry reused role, schema, password and empty ledger")
    r.start()
    restore()
    crash("after")
    r.check_selection(INITIAL)
    release = r.selected()
    prepared = proof()
    r.start()
    assert release == r.selected() and prepared == proof()
    print("Lost publication result. Selected release started without setup.")
    r.drain()


def unaffected(name, reason, *, fault=None, extra=None):
    before = proof()
    settings = digest(r.SECRET)
    running = r.passport()
    r.setup(name, reason=reason, fault=fault, extra=extra)
    assert digest(r.SECRET) == settings and proof() == before and r.passport() == running
    r.restart()


def bundle():
    pins = json.loads(MANIFEST.read_bytes())
    dependency = next(item for item in pins["dependencies"] if item["package"] == "aiohappyeyeballs")
    path = BUNDLE / dependency["wheel"]
    pin = pins["core"]
    for file, data, message in (
        (MANIFEST, MANIFEST.read_bytes() + b" ", "core.manifest sha256 mismatch"),
        (BUNDLE / pin["wheel"], (r.ROOT / "ordinary.whl").read_bytes(), "maxitor: wheel sha256 mismatch"),
        (path, path.read_bytes() + b"!", "aiohappyeyeballs: wheel sha256 mismatch"),
        (path, None, "aiohappyeyeballs=="),
    ):
        with changed(file, data):
            unaffected(UPDATE, message)
    pins["dependencies"].remove(dependency)
    with changed(MANIFEST, json.dumps(pins).encode()):
        profile = r.profile(UPDATE)
        profile["core"]["sha256"] = digest(MANIFEST)
        unaffected(r.write("omitted-pin.yaml", profile), "missing aiohappyeyeballs required by aiohttp")


def failures():
    restore()
    data = r.profile(INITIAL)
    settings = data["extensions"][0]["settings"]
    settings[r.KEY] = {"env": "STAND_KEY"}
    r.setup(r.write("environment.yaml", data), extra={"STAND_KEY": (r.ROOT / "private/initial").read_text()})
    r.start()
    bundle()
    data = r.profile(UPDATE)
    pin = data["extensions"][0]
    path = r.ROOT / pin["wheel"]
    files = contents(path)
    (meta,) = (key for key in files if key.endswith(".dist-info/METADATA"))
    files[meta] = files[meta].replace(b"Requires-Dist: ", b"Requires-Dist: maxitor>=9\nRequires-Dist: ", 1)
    replacement = r.ROOT / "conflict" / path.name
    pack(replacement, files)
    pin.update(wheel=str(replacement.relative_to(r.ROOT)), sha256=digest(replacement))
    unaffected(r.write("conflict.yaml", data), "dependencies of maxitor-extension-probe failed")
    transfer_failures()


def transfer_failures():
    unaffected(UPDATE, "probe: cannot write prepared payload", fault="write")
    password = proof()
    old = r.SECRET.resolve()
    for fault in ("launch", "transfer"):
        with hidden(r.RULE) if fault == "launch" else nullcontext():
            unaffected(
                UPDATE, "private settings operation or login refused", fault=None if fault == "launch" else fault
            )
    r.setup(UPDATE)
    r.check_selection(UPDATE, old)
    assert proof() == password
    r.restart()
    assert r.observations()[-1][2] == "updated"
    print("File and environment secrets, 0600 ownership, previous password and changed profile verified")
    r.drain()


def competing():
    restore()
    processes = [
        subprocess.Popen(
            [sys.executable, "-m", "extension_host.faults", "concurrent", r.ROOT / name],
            env={**r.installer_env(), "PYTHONPATH": "/harness"},
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            **r.user(r.INSTALLER),
        )
        for name in (INITIAL, UPDATE)
    ]
    replies = [r.clean(child.communicate(timeout=300)[0]) for child in processes]
    codes = [child.returncode for child in processes]
    assert sorted(codes) == [0, 1] and "stale setup candidate" in replies[codes.index(1)], replies
    r.check_selection((INITIAL, UPDATE)[codes.index(0)])
    print("Two setups staged from the same baseline. One published, one stale candidate refused.")
    children = []
    try:
        for port in (r.PORT, r.PORT + 1):
            log = r.ROOT / f"{port}.log"
            children.append((r.spawn(port, log), port, log))
        for child, port, log in children:
            r.ready(child, port, log)
        r.observe()
        assert len(r.observations()) == 2 and len(r.inventory()) == 1
        print("Both starts ready, one ledger entry per file, one activation, two observations")
    finally:
        for child, _, log in children:
            if child.poll() is None:
                child.terminate()
            child.wait(timeout=20)
            r.clean(log.read_text())


def recovery():
    restore()
    r.setup(INITIAL)
    r.start()
    initial = os.readlink(r.LINK)
    first = r.observations()[0]
    history = r.ledger()
    r.setup(UPDATE)
    r.drain()
    update = os.readlink(r.LINK)
    r.change("""CREATE FUNCTION public.interrupt_label() RETURNS event_trigger LANGUAGE plpgsql AS $$
                BEGIN IF current_user = 'ext_probe' THEN RAISE EXCEPTION 'stand fault'; END IF; END $$;
                CREATE EVENT TRIGGER interrupt_label ON ddl_command_end WHEN TAG IN ('ALTER TABLE')
                EXECUTE FUNCTION public.interrupt_label()""")
    try:
        rejected("migration 0002_label.sql failed")
        assert not r.value("""SELECT EXISTS(SELECT 1 FROM information_schema.columns
                            WHERE table_schema='ext_probe' AND table_name='observations' AND column_name='label')""")
        assert r.ledger() == history
    finally:
        r.change("DROP EVENT TRIGGER interrupt_label; DROP FUNCTION public.interrupt_label()")
    r.start()
    assert r.observations()[0] == first and len(r.ledger()) == 2
    baseline = checkpoint()
    for fault in ("downgrade", "disappearance"):
        restore(baseline)
        if fault == "downgrade":
            select(initial)
            rejected("requested 1.0.0 below release floor 1.1.0")
            select(update)
        else:
            with hidden(r.LINK.parent):
                rejected("missing enabled extensions: probe")
        r.start()
        assert r.observations()[0] == first and r.ledger()[0] == history[0] and len(r.ledger()) == 2
        r.drain()
        print(fault, "recovered without rewriting data")


def run():
    provisioning()
    failures()
    competing()
    recovery()
