"""T088. Refuse faulty inputs at the owning stage before exposing a ready server."""

import asyncio
import json
import os
from contextlib import ExitStack, contextmanager

from maxitor.core.extensions.dispatch import Dispatch
from maxitor.core.extensions.stand.private_read import registry

from aoa.action_machine.graph.node_graph_coordinator_factory import create_node_graph_coordinator
from aoa.action_machine.runtime.action_product_machine import ActionProductMachine

from . import capacity
from . import runner as r
from .build_host import contents, pack
from .build_probe import digest
from .check_host import refuses
from .contracts import PAIR, SOCKET, claim, target
from .scenarios import INITIAL, changed, hidden, lock, rejected

PASSPORT = "maxitor_probe/maxitor-extension.yaml"
ENTRY = "maxitor_probe/__init__.py"


def author(wheel, reason, *, version=r.VERSION, core=None, code=1):
    args = ["maxitor", "extension", "check", wheel, "--core", version]
    if core:
        args.extend(["--core-wheel", core])
    print("extension review", r.command(args, contains=(reason,), code=code))


def variant(key, old, new, *, outsider=False):
    profile = r.profile(INITIAL)
    (item,) = profile["extensions"]
    path = r.ROOT / item["wheel"]
    files = contents(path)
    assert old in files[key]
    files[key] = files[key].replace(old, new, 1)
    if outsider:
        (point,) = (f for f in files if f.endswith("/entry_points.txt"))
        files[point] = files[point].replace(b"probe =", b"outsider =")
        item["id"] = "outsider"
    path = r.ROOT / "modified" / path.name
    pack(path, files)
    item.update(wheel="modified/" + path.name, sha256=digest(path))
    return path, profile


@contextmanager
def installed(key, old, new, *, outsider=False):
    """Consistent candidate bytes keep origin checks independent of the contract being tested."""
    path, profile = variant(key, old, new, outsider=outsider)
    data = lock()
    (item,) = data["extensions"]
    item.update(id=profile["extensions"][0]["id"], sha256=digest(path))
    folder = r.LINK / "probe"
    site = r.LINK.resolve().parent / "runtime/lib/python3.12/site-packages"
    (info,) = site.glob("maxitor_extension_probe-*.dist-info")
    origin = info / "direct_url.json"
    url = json.loads(origin.read_bytes())
    url["archive_info"]["hashes"]["sha256"] = item["sha256"]
    files = contents(path)
    with ExitStack() as stack:
        for file, replacement in [
            (r.LOCK, json.dumps(data).encode()),
            (folder / path.name, path.read_bytes()),
            (folder / "maxitor-extension.yaml", files[PASSPORT]),
            (site / key, files[key]),
            (origin, json.dumps(url).encode()),
        ]:
            stack.enter_context(changed(file, replacement))
        if outsider:
            point = info / "entry_points.txt"
            stack.enter_context(changed(point, files[point.relative_to(site).as_posix()]))
            other = folder.with_name("outsider")
            folder.rename(other)
            stack.callback(other.rename, folder)
            (other / "probe.env").rename(other / "outsider.env")
            stack.callback((other / "outsider.env").rename, other / "probe.env")
        yield


def inputs():
    (ordinary,) = (r.ROOT / "ordinary").glob("maxitor-*.whl")
    (wheel,) = (r.ROOT / "wheels").glob("*-1.0.0-*.whl")
    absent = f"probe requires socket probe-read, missing from maxitor {r.VERSION}"
    author(wheel, "--core-wheel", version="4.21.1", code=2)
    author(wheel, "cannot read core wheel", core=r.ROOT / "absent.whl")
    author(wheel, f"requested maxitor 4.21.1, found {r.VERSION}", core=ordinary, version="4.21.1")
    author(wheel, absent, core=ordinary)
    bad, _ = variant(ENTRY, b"from contextlib", b"import maxitor.core.server\nfrom contextlib")
    author(bad, "forbidden import")
    stranger, request = variant(PASSPORT, b"id: probe", b"id: outsider", outsider=True)
    reason = "outsider is not a permitted consumer of probe-read"
    author(stranger, reason)
    r.setup(r.write("unlisted.yaml", request), reason=reason)
    for fault in ("ordinary", "missing", "inline", "digest"):
        data = r.profile(INITIAL)
        (item,) = data["extensions"]
        if fault == "ordinary":
            data["core"] = {"manifest": "ordinary/manifest.json", "sha256": digest(ordinary.parent / "manifest.json")}
            expected = absent
        elif fault == "digest":
            item["sha256"] = "a" * 64
            expected = "probe: wheel sha256 mismatch"
        elif fault == "missing":
            item["settings"][r.KEY] = {"env": "NO_SUCH_STAND_KEY"}
            expected = "missing or unsafe private reference"
        else:
            item["settings"][r.KEY] = (r.ROOT / "private/initial").read_text()
            expected = "requires a private reference"
        name = r.write(f"{fault}.yaml", data)
        if fault == "inline":
            os.chown(r.ROOT / name, r.INSTALLER, r.GROUP)
            (r.ROOT / name).chmod(0o600)
        try:
            r.setup(name, reason=expected)
        finally:
            (r.ROOT / name).unlink()
    assert not r.LINK.exists() and not r.exists("ext_probe.extension_migrations")


def omitted():
    profile = r.profile(INITIAL)
    profile["extensions"] = []
    r.setup(r.write("omitted.yaml", profile), reason="missing prepared or enabled extensions: probe")


def payloads():
    folder = r.LINK / "probe"
    site = r.LINK.resolve().parent / "runtime/lib/python3.12/site-packages"
    (wheel,) = folder.glob("*.whl")
    (info,) = site.glob("maxitor_extension_probe-*.dist-info")
    data = lock()
    data["extensions"].append(data["extensions"][0])
    grants = lock()
    grants["extensions"][0]["sockets"][SOCKET] = {}
    for path, replacement, reason in (
        (wheel, b"changed", "sha256 mismatch"),
        (r.LOCK, b"{", "invalid extensions.lock"),
        (r.LOCK, json.dumps(data).encode(), "invalid extensions.lock"),
        (r.LOCK, json.dumps(grants).encode(), "probe requires probe-read.version"),
        (folder / "maxitor-extension.yaml", b"wrong", "differs from the verified wheel"),
        (site / ENTRY, b"changed", "installed payload mismatch"),
        (r.SECRET, None, "settings or payload files differ"),
        (r.SECRET, b"", "missing or unsafe private settings"),
    ):
        with changed(path, replacement):
            rejected(reason)
    with hidden(info):
        rejected("missing or ambiguous installed distribution")
    for obj, reason in (("ROLE", "cannot open private login"), ("SCHEMA", "expected role and private schema")):
        if obj == "ROLE":
            r.change("ALTER ROLE ext_probe RENAME TO absent_probe")
        else:
            r.change("ALTER SCHEMA ext_probe RENAME TO absent")
        try:
            rejected(reason)
        finally:
            r.change(
                "ALTER ROLE absent_probe RENAME TO ext_probe"
                if obj == "ROLE"
                else "ALTER SCHEMA absent RENAME TO ext_probe"
            )
    with installed(PASSPORT, b">=4.22,<5", b">=9,<10"):
        rejected("probe requires maxitor >=9,<10")
    with installed(PASSPORT, b"probe-read", b"missing-read"):
        rejected("requires socket missing-read")
    with installed(PASSPORT, b"id: probe", b"id: outsider", outsider=True):
        rejected("outsider is not a permitted consumer of probe-read")
    with installed(ENTRY, b"from contextlib", b"raise RuntimeError()\nfrom contextlib"):
        rejected("import of verified entry point failed")
    assert not r.ledger()
    with installed(ENTRY, b"    socket =", b"    raise RuntimeError()\n    socket ="):
        r.start("probe: binding failed")
        assert not r.inventory() and len(r.ledger()) == 1
    missing_ledger(False)


def missing_ledger(enabled):
    assert bool(r.inventory()) == enabled and r.exists("ext_probe.observations")
    before = r.state()
    for op in ("setup", "startup"):
        r.change("ALTER TABLE ext_probe.extension_migrations RENAME TO hidden")
        try:
            if op == "setup":
                r.setup(INITIAL, reason="missing ext_probe.extension_migrations")
            else:
                rejected("missing ext_probe.extension_migrations")
            assert not r.exists("ext_probe.extension_migrations")
        finally:
            r.change("ALTER TABLE ext_probe.hidden RENAME TO extension_migrations")
        assert before == r.state()
        print(op, "missing ledger, enabled", enabled, "no replay or replacement")


async def isolation():
    machine = ActionProductMachine(graph_coordinator=create_node_graph_coordinator())
    grants = {"probe": {SOCKET: ("version",)}, "probe_peer": {SOCKET: ()}}
    dispatch = Dispatch(machine, target(2, PAIR), registry(2, PAIR), [claim(), claim("probe_peer", ())], grants)
    async with dispatch.connect("probe") as allowed, dispatch.connect("probe_peer") as peer:
        assert (await allowed.sockets[SOCKET].read_version()).version == r.passport()["version"]
        with refuses(PermissionError, "permission_denied"):
            await peer.sockets[SOCKET].read_version()
    with refuses(PermissionError, "stale_handle"):
        await allowed.sockets[SOCKET].read_version()


def run():
    inputs()
    r.setup(INITIAL)
    omitted()
    before = r.state()
    capacity.run()
    assert before == r.state()
    payloads()
    r.start()
    asyncio.run(isolation())
    r.change(
        "CREATE SCHEMA ext_other; CREATE TABLE ext_other.private(id uuid); "
        "CREATE SCHEMA plugin_data; CREATE TABLE plugin_data.private(id uuid)"
    )
    assert r.inspector("isolation")
    print("Caller and four qualified schema reads isolated. Token checks recorded in T017.")
    r.drain()
    # The enabled row alone must also prevent an omission.
    target_link = os.readlink(r.LINK)
    r.LINK.unlink()
    try:
        omitted()
    finally:
        r.LINK.symlink_to(target_link)
    missing_ledger(True)
