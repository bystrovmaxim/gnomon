"""Independent data snapshots inside a single group-owned PostgreSQL cluster."""

import json
import os
import shutil
from contextlib import contextmanager
from pathlib import Path

from . import runner as r

INITIAL = "probe-1.0.yaml"
UPDATE = "probe-1.1.yaml"


def select(target):
    link = r.LINK.with_name("next")
    link.symlink_to(target)
    link.replace(r.LINK)


def checkpoint():
    r.drain()
    r.change("CREATE DATABASE checkpoint_db TEMPLATE maxitor", database="postgres")
    return os.readlink(r.LINK), (r.ROOT / "expected.json").read_bytes()


def restore(snapshot=None):
    """Discard only the group's scratch database. Preserve every immutable release."""
    r.drain()
    if not Path("/.dockerenv").is_file() or not (r.ROOT / "credentials").is_file():
        raise RuntimeError("Expected a disposable stand container")
    r.change("DROP DATABASE maxitor", database="postgres")
    template = "checkpoint_db" if snapshot else "pristine"
    r.change(f"CREATE DATABASE maxitor TEMPLATE {template}", database="postgres")
    r.change("GRANT CREATE ON DATABASE maxitor TO maxitor_installer")
    if snapshot:
        select(snapshot[0])
        (r.ROOT / "expected.json").write_bytes(snapshot[1])
    else:
        r.LINK.unlink(missing_ok=True)
        r.change("DROP ROLE IF EXISTS ext_probe")
        archive = r.LINK.parent / ".prepared"
        if archive.exists():
            archive.rename(archive.with_name("previous-" + os.urandom(5).hex()))
    for (role,) in r.rows("SELECT rolname FROM pg_roles WHERE rolname LIKE 'plg\\_%'"):
        assert role.replace("_", "").isalnum()
        r.change(f'DROP ROLE "{role}"')
    for folder in ("runtime",) if snapshot else ("store", "runtime"):
        path = r.ROOT / folder
        if path.exists():
            shutil.rmtree(path)
        path.mkdir()
        os.chown(path, r.INSTALLER, r.GROUP)


@contextmanager
def changed(path, data=None):
    """One file fault at a time, including its original owner and mode."""
    original = path.read_bytes()
    info = path.stat()
    try:
        if data is None:
            path.unlink()
        else:
            path.write_bytes(data)
        yield
    finally:
        path.write_bytes(original)
        os.chown(path, info.st_uid, info.st_gid)
        path.chmod(info.st_mode)


@contextmanager
def hidden(path):
    hidden_path = path.with_name("." + path.name)
    path.rename(hidden_path)
    try:
        yield
    finally:
        hidden_path.rename(path)


def lock():
    return json.loads(r.LOCK.read_bytes())


def rejected(reason):
    before = r.state()
    r.start(reason)
    assert before == r.state()
