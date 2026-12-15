# packages/maxitor/maxitor-core/tests/extension_host/deployment.py
"""A private, deterministic installed wheel tree and recording startup services."""

import asyncio
import hashlib
import importlib.util
import io
import json
import os
import sys
from contextlib import asynccontextmanager
from pathlib import Path
from zipfile import ZipFile

import yaml
from maxitor.core.datamodel.platform.enabled_extension import EnabledExtension
from maxitor.core.extensions.settings_file import PASSWORD, write_settings
from maxitor_plugin_sdk.extensions.lock import Entry, Lock

from .contracts import VERSION, target
from .private_read import registry

_fixture = Path(__file__).resolve().parents[4] / "maxitor-plugin-sdk/tests/extension_wheels.py"
_spec = importlib.util.spec_from_file_location("extension_wheels", _fixture)
assert _spec and _spec.loader
wheels = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(wheels)

SOURCE = b"""from contextlib import asynccontextmanager
from pathlib import Path
log = Path(__file__).parents[4] / 'calls'
def note(kind):
    with log.open('a') as stream:
        stream.write(kind + ':' + __name__ + '\\n')
note('import')
@asynccontextmanager
async def bind(binding):
    note('enter')
    try:
        yield
    finally:
        note('exit')
"""


class Deployment:
    """Test files use the same manifest, RECORD, entry point and approval shapes as pip installs."""

    def __init__(self, tmp: Path, generation: str = "a" * 32) -> None:
        self.link = tmp / "current"
        self.generation = generation
        self.release = tmp / "releases" / generation
        self.folder = self.release / "extensions"
        self.runtime = self.release / "runtime"
        self.site = self.runtime / f"lib/python{sys.version_info.major}.{sys.version_info.minor}/site-packages"
        self.folder.mkdir(parents=True)
        self.site.mkdir(parents=True)
        (self.runtime / "bin").mkdir()
        (self.runtime / "bin/python").symlink_to(sys.executable)
        (self.runtime / "pyvenv.cfg").write_text("include-system-site-packages = false\n")
        self.entries = []
        self.log = self.runtime / "calls"
        self.seal()
        self.select()

    def add(self, identity="probe", *, source=SOURCE, core=">=4.22,<5", approved=True, version="1.0.0"):
        package = "startup_" + identity
        distribution = "startup-" + identity.replace("_", "-")
        root = self.folder / identity
        root.mkdir(mode=0o700)
        passport = yaml.safe_load(wheels.PASSPORT)
        passport.update(id=identity, version=version, core=core)
        raw = yaml.safe_dump(passport).encode()
        info = f"{package}-{version}.dist-info"
        files = {
            f"{package}/__init__.py": source,
            f"{package}/maxitor-extension.yaml": raw,
            f"{package}/migrations/0001_start.sql": b"SELECT 1;\n",
            f"{info}/entry_points.txt": f"[maxitor.extensions]\n{identity} = {package}:bind\n".encode(),
        }
        data = wheels.wheel(distribution, version, files)
        wheel = f"{package}-{version}-py3-none-any.whl"
        digest = hashlib.sha256(data).hexdigest()
        (root / wheel).write_bytes(data)
        (root / "maxitor-extension.yaml").write_bytes(raw)
        write_settings(
            root / f"{identity}.env",
            {"MAXITOR_PROBE_LABEL": identity, "MAXITOR_PROBE_KEY": "never-echo-this", PASSWORD: "login-secret"},
        )
        with ZipFile(io.BytesIO(data)) as archive:
            archive.extractall(self.site)
        (self.site / info / "direct_url.json").write_text(
            json.dumps({"url": "file:///reviewed/" + wheel, "archive_info": {"hashes": {"sha256": digest}}})
        )
        self.entries.append(
            Entry(identity, distribution, version, wheel, digest, {"probe-read": ("version",)} if approved else {})
        )
        self.seal()
        return root

    def seal(self):
        self.lock = Lock(
            self.generation, VERSION, "1" * 64, "2" * 64, tuple(sorted(self.entries, key=lambda item: item.id))
        )
        (self.folder / "extensions.lock").write_bytes(self.lock.encode())

    def select(self):
        sibling = self.link.with_name("next")
        sibling.symlink_to(self.folder.relative_to(self.link.parent))
        os.replace(sibling, self.link)

    def calls(self):
        return self.log.read_text().splitlines() if self.log.exists() else []


class Database:
    def __init__(self, host):
        self.host = host
        self.rows = []

    async def ledger(self, identity):
        self.host.events.append("ledger:" + identity)
        if self.host.fault in {"role", "schema", "ledger"} and identity == self.host.identities[-1]:
            raise ValueError(f"{identity}: {self.host.fault} ext_{identity}.extension_migrations")
        return tuple(self.rows)

    async def apply(self, identity, sql, record):
        self.host.events.append("migrate:" + identity)
        if self.host.fault == "migration" and identity == self.host.identities[-1]:
            raise RuntimeError("never-echo-this")
        self.rows.append(record)


class RecordingRuntime:
    def __init__(self, *identities):
        self.identities = identities or ("probe",)
        self.capacity = len(self.identities)
        self.db = {key: Database(self) for key in self.identities}
        self.events = []
        self.mutex = asyncio.Lock()
        self.fault = None
        self.active = ()
        self.stored = []
        self.conflicts = ()

    @asynccontextmanager
    async def guard(self):
        async with self.mutex:
            self.events.append("locked")
            try:
                yield self
            finally:
                self.events.append("released")

    def build(self, selection, lock):
        return target(self.capacity, self.identities), registry(self.capacity, self.identities)

    async def enabled(self, session):
        assert self.mutex.locked()
        return self.active

    async def compatibility(self, session, lock):
        return self.conflicts

    @asynccontextmanager
    async def database(self, identity, password):
        assert self.mutex.locked() and password == "login-secret"
        self.events.append("open:" + identity)
        try:
            yield self.db[identity], None
        finally:
            self.events.append("close:" + identity)

    async def record(self, session, lock):
        assert self.mutex.locked()
        if self.fault == "activation":
            raise RuntimeError("never-echo-this")
        self.stored.append(lock)
        self.active = tuple(
            EnabledExtension.partial(
                extension_key=item.id,
                package_name=item.package,
                version=item.version,
                wheel_sha256=item.sha256,
                generation=lock.generation,
            )
            for item in lock.extensions
        )
