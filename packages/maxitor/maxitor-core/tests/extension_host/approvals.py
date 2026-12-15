"""T086. Only the additional operator approval may turn this refusal into success."""

from maxitor_plugin_sdk.extensions.lock import read_lock

from . import runner as r


def run():
    current = r.profile("probe-1.0.yaml")
    current["extensions"][0]["sockets"]["probe-read"] = {}
    r.setup(
        r.write("denied.yaml", current),
        reason="permission_denied: probe requires probe-read.version, missing from profile",
    )
    assert not r.exists("ext_probe.extension_migrations")
    r.setup("probe-1.0.yaml")
    r.start()
    original = r.state()
    assert r.LOG.read_text().count("probe-read.sdk denied") == 1
    update = r.profile("probe-1.1.yaml")
    (entry,) = update["extensions"]
    assert current["core"] == update["core"]
    result = r.command(
        ["maxitor", "extension", "check", r.ROOT / entry["wheel"], "--core", r.VERSION],
        contains=("probe-read.version", "probe-read.sdk", entry["sha256"]),
    )
    print("author accepts", result.splitlines()[0], entry["sha256"])
    r.setup("probe-1.1.yaml", reason="permission_denied: probe requires probe-read.sdk, missing from profile")
    assert r.state() == original
    r.observe()
    entry["sockets"]["probe-read"].append("sdk")
    assert update == r.profile("approved.yaml")
    r.setup("approved.yaml")
    assert r.inventory() == original[1] and r.passport()["version"] == r.VERSION
    r.drain()
    assert r.LOG.read_text().count("probe-read.sdk denied") == 2
    r.start()
    assert f"approved sdk={r.passport()['sdk']}" in r.LOG.read_text()
    assert read_lock(r.LOCK.read_bytes()).extensions[0].sockets == {"probe-read": ("sdk", "version")}
    assert r.observations()[0] == original[3][0]
    print("Original binding denied sdk through shutdown. Approved both reads with identical input digests.")
    r.drain()
