"""Check the serving wheel, refused selections and real offline dependency resolution on Linux."""

import hashlib
import json
import os
import sys
from importlib.metadata import version
from pathlib import Path
from zipfile import ZipFile

import yaml
from extension_host import runner
from extension_host.system import CORE, LINK, LOCK, ROOT, command, inventory, rows, value

from .runtime import initialize, setup

BUNDLE = ROOT / "bundle"
BASELINE = ROOT / "baseline"
OLD = "4.22.0"
CURRENT_SDK = "2.4.0"
CURRENT_NOTES = "maxitor-plugin-template==0.22.0"


def resolve(package, expected):
    args = [
        sys.executable,
        "-m",
        "pip",
        "install",
        "-q",
        "--disable-pip-version-check",
        "--no-index",
        "--ignore-installed",
        "--dry-run",
        "--report",
        "-",
    ]
    for directory in (BUNDLE, BASELINE, ROOT / "wheels"):
        args.extend(["--find-links", directory])
    output = command([*args, *package.split()], code=0 if expected else 1)
    if expected:
        installs = json.loads(output)["install"]
        (sdk,) = [
            entry["metadata"]["version"] for entry in installs if entry["metadata"]["name"] == "maxitor-plugin-sdk"
        ]
        assert sdk == expected
        return sdk


def refuse(current):
    before = (inventory(), LOCK.read_bytes(), os.readlink(LINK))
    for wrong in ("legacy", "socket"):
        profile = runner.profile("events.yaml")
        if wrong == "socket":
            profile["extensions"][0]["sockets"]["events-accept"].remove("skip")
        else:
            manifest = json.loads((BUNDLE / "manifest.json").read_bytes())
            for k, pattern in (("core", "maxitor-4.22.0-*"), ("sdk", "maxitor_plugin_sdk-1.11.0-*")):
                (wheel,) = BASELINE.glob(pattern + ".whl")
                pin = (
                    manifest["core"]
                    if k == "core"
                    else next(entry for entry in manifest["dependencies"] if entry["package"] == "maxitor-plugin-sdk")
                )
                pin.update(
                    version=wheel.name.split("-")[1],
                    wheel=wheel.name,
                    sha256=hashlib.sha256(wheel.read_bytes()).hexdigest(),
                )
            for wheel in BUNDLE.glob("*.whl"):
                if wheel.name.startswith(("maxitor-", "maxitor_plugin_sdk-")):
                    continue
                if not (BASELINE / wheel.name).exists():
                    os.link(wheel, BASELINE / wheel.name)
            target = BASELINE / "old.json"
            target.write_text(json.dumps(manifest))
            profile["core"] = dict(manifest="baseline/old.json", sha256=hashlib.sha256(target.read_bytes()).hexdigest())
        runner.write("refuse.yaml", profile)
        command(["maxitor", "setup", "--profile", ROOT / "refuse.yaml"], code=1, env=runner.installer_env())
        assert before == (inventory(), LOCK.read_bytes(), os.readlink(LINK))
        assert runner.passport()["version"] == current


def verify():
    info = runner.passport()
    installed = Path(__import__("maxitor.core", fromlist=["core"]).__file__).parent / "maxitor-core.yaml"
    (core,) = BUNDLE.glob("maxitor-*.whl")
    current = core.name.split("-")[1]
    assert version("maxitor") == current
    with ZipFile(core) as wheel:
        assert installed.read_bytes() == wheel.read("maxitor/core/maxitor-core.yaml")
    assert info == dict(yaml.safe_load(installed.read_bytes()), version=version("maxitor"))
    assert version("maxitor-plugin-sdk") == CURRENT_SDK
    assert info["reads"]["plugin-passport"] == [3, 4, 5, 6, 7]
    assert sorted(rows("SELECT code FROM organization.organization")) == [["atlas"], ["birch"]]
    assert value("""SELECT bool_and(tableowner=CASE WHEN tablename='extension_migrations'
                 THEN 'maxitor_installer' ELSE 'ext_events' END) FROM pg_tables WHERE schemaname='ext_events'""")
    for role, table in (
        ("maxitor_core", "ext_events.event_deliveries"),
        ("ext_events", "platform.account"),
        ("maxitor_installer", "ext_events.event_deliveries"),
    ):
        assert not value("SELECT has_table_privilege($1::name,$2::text,'SELECT')", role, table)
    matrix = {}
    for release, sdk in ((OLD, "1.11.0"), (current, CURRENT_SDK)):
        for extra in ("core", "plugins"):
            package = f"maxitor[{extra}]=={release}"
            matrix[package] = resolve(package, sdk)
    for project, sdk in (
        ("maxitor-plugin-template==0.18.0", "1.11.0"),
        (CURRENT_NOTES, CURRENT_SDK),
        ("maxitor-plugin-event-log==1.3.0", CURRENT_SDK),
    ):
        matrix[project] = resolve(project, sdk)
    resolve(f"{CURRENT_NOTES} maxitor-plugin-sdk==1.11.0", None)
    resolve(f"maxitor-plugin-template==0.18.0 maxitor-plugin-sdk=={CURRENT_SDK}", None)
    refuse(current)
    print(json.dumps(dict(passport=info, resolved=matrix, refused=["format 1", "missing skip"], isolated=True)))


def upgrade():
    # A separate cluster has no selected generation. Migrate it first with the original installed tools.
    directory = ROOT / "old"
    directory.mkdir()
    for pattern in ("maxitor-4.22.0-*", "maxitor_plugin_sdk-1.11.0-*"):
        with ZipFile(next(BASELINE.glob(pattern))) as archive:
            archive.extractall(directory)
    env = runner.environment() | {"PYTHONPATH": str(directory)}
    command(
        ["python", "-c", "from importlib.metadata import version; assert version('maxitor')=='4.22.0'"],
        uid=CORE,
        env=env,
    )
    command(["maxitor-core", "migrate"], uid=CORE, env=env)
    initialize()
    log = ROOT / "plain.log"
    plain = runner.spawn(8766, log)
    try:
        runner.ready(plain, 8766, log)
        assert runner.passport(8766)["passport"] == 2 and not inventory()
    finally:
        plain.terminate()
        plain.wait(timeout=10)
    setup()
    # Alter only the disposable selection. The loader must refuse it before registering any extension.
    original = LOCK.read_bytes()
    try:
        LOCK.write_bytes(original + b"invalid")
        bad = runner.spawn(8766, log)
        try:
            assert bad.wait(timeout=15) != 0 and not inventory()
        finally:
            if bad.poll() is None:
                bad.terminate()
                bad.wait(timeout=10)
    finally:
        LOCK.write_bytes(original)
    print("Upgraded the baseline, served plain core and rejected a damaged selection")
