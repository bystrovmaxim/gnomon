"""Fixture projects for plugin review. Build only in the disposable host folder."""

import runpy

import yaml

from .build_probe import ROOT, edit, wheel

PLUGIN = "org.example.dependent"
NOTES_ID = "io.github.bystrovmaxim.notes"


def project(directory, *, mixed=False):
    package = directory / "src/dependent"
    web = package / "web"
    web.mkdir(parents=True)
    (web / "app").mkdir()
    (web / "package.json").write_text('{"name":"dependent","private":true,"dependencies":{"next":"^16.4.6"}}')
    (web / "package-lock.json").write_text('{"lockfileVersion":3,"packages":{"":{"dependencies":{"next":"^16.4.6"}}}}')
    (web / "app/page.tsx").write_text("export default function Page() { return null; }\n")
    (package / "__init__.py").write_text('"""Stand plugin for the admission tests."""\n')
    (package / "app.py").write_text("from fastapi import FastAPI\n\ndef create_app():\n    return FastAPI()\n")
    (package / "navigation.yaml").write_text("""navigation: 4
nodes:
  - id: dependent
    attach: root
    title: Dependent
    order: 90
    page: /
""")
    if mixed:
        (package / "schema.yaml").write_text("""schema: 1
tables:
  entry:
    description: A stand entry.
    columns:
      title: {type: text, nullable: false, description: Stand entry title.}
""")
    name = "mixed" if mixed else "dependent"
    requirements = [{"extension": "probe", "version": ">=1.0,<2"}]
    if mixed:
        requirements.append({"id": NOTES_ID, "version": ">=0.18,<1", "source": {"pip": "maxitor-plugin-template"}})
    passport = {
        "passport": 4,
        "id": f"org.example.{name}",
        "name": name,
        "version": "1.0.0",
        "sdk": 1,
        "title": name.title(),
        "description": "Check admission on the extension stand.",
        "requires": {"maxitor": ">=4.21.1,<5"},
        "dependencies": requirements,
        "backend": {"app": "dependent.app:create_app"},
        "frontend": {"source": "dependent/web", "navigation": "dependent/navigation.yaml"},
    }
    if mixed:
        passport["database"] = {"schema": "dependent/schema.yaml"}
    (package / "maxitor-plugin.yaml").write_text(yaml.safe_dump(passport))
    (directory / "pyproject.toml").write_text(f"""[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[project]
name = "stand-{name}"
version = "1.0.0"
requires-python = ">=3.12"
dependencies = ["maxitor-plugin-sdk>=1.11,<2"]

[tool.hatch.build.targets.wheel]
packages = ["src/dependent"]
""")


def notes(directory):
    """The probe-only stand needs an ordinary, SDK 1 release with no extension dependencies."""
    project(directory)
    source = directory / "src/dependent"
    path = source / "maxitor-plugin.yaml"
    passport = yaml.safe_load(path.read_bytes())
    passport.update(passport=3, id=NOTES_ID, name="notes", title="Notes", version="0.18.0", dependencies=[])
    path.write_text(yaml.safe_dump(passport))
    edit(source / "navigation.yaml", "id: dependent", "id: notes")
    edit(source / "navigation.yaml", "title: Dependent", "title: Notes")
    edit(directory / "pyproject.toml", "stand-dependent", "maxitor-plugin-template")
    edit(directory / "pyproject.toml", 'version = "1.0.0"', 'version = "0.18.0"')


def build(root):
    for name in ("dependent", "mixed"):
        project(root / name, mixed=name == "mixed")
        wheel(root / name, root / "plugins")
    notes(root / "notes")
    wheel(root / "notes", root / "plugins")
    targets = root / "targets"
    notes(targets / "notes")
    edit(targets / "notes/src/dependent/maxitor-plugin.yaml", ">=4.21.1,<5", ">=4.7,<5")
    fixtures = runpy.run_path(str(ROOT / "packages/maxitor-plugin-sdk/tests/extension_wheels.py"))
    for number, passport in (("4.7.0", "CORE_470"), ("4.21.1", "CORE_4211")):
        data = fixtures["core"](number, passport=fixtures[passport], catalog=None)
        (targets / f"maxitor-{number}-py3-none-any.whl").write_bytes(data)
