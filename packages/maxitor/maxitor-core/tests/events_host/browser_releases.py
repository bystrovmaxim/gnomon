"""Build private, per-organization identities for the real marketplace browser journey."""

import hashlib
import json
import secrets
import sys
from pathlib import Path
from zipfile import ZipFile

import yaml
from browser_controls import install_controls
from optional_build import build
from reference_build import consumers


def prepare(project, variant, name, writer):
    """A private marketplace identity belongs to one organization, including across test runs."""
    short = writer if name == "optional_writer" else "optional_observer_" + secrets.token_hex(5)
    source = project / "src" / name
    for file in project.rglob("*"):
        if not file.is_file():
            continue
        value = file.read_text()
        for old, new in {"optional_writer": writer, name: short}.items():
            value = value.replace(old, new).replace(old.replace("_", "-"), new.replace("_", "-"))
        file.write_text(value)
    folder = source.rename(source.with_name(short))
    if variant != "standalone":
        install_controls(folder, writer=name == "optional_writer")
    return short


def releases(root, *, references=False):
    writer = "optional_writer_" + secrets.token_hex(5)

    def customize(project, variant, name):
        return prepare(project, variant, name, writer)

    result = {}
    paths = (
        consumers(root / "references", suffix=secrets.token_hex(5))
        if references else build(root, ("standalone", "writer", "mixed"), customize=customize)
    )
    for variant, path in paths.items():
        with ZipFile(path) as wheel:
            (filename,) = [entry for entry in wheel.namelist() if entry.endswith("/maxitor-plugin.yaml")]
            passport = yaml.safe_load(wheel.read(filename))
        result[variant] = {
            "path": str(path),
            "id": passport["id"],
            "shortName": passport["name"],
            "title": passport["title"],
            "version": passport["version"],
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        }
    return result


if __name__ == "__main__":
    if len(sys.argv) != 2 and sys.argv[2:] != ["--references"]:
        raise SystemExit("expected DIRECTORY [--references]")
    print(json.dumps(releases(Path(sys.argv[1]), references=len(sys.argv) == 3)))
