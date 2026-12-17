"""Keep the distributed guide in sync with the three TypeScript entry points and the examples."""

import json
import re
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[2]
PACKAGE = ROOT / "packages/gnomon-graph-viewer"
DOCS = PACKAGE / "docs"
SRC = PACKAGE / "src"


def exports(module: Path) -> set[str]:
    """Follow named and star re-exports without requiring an npm install in the Python test job."""
    text = module.read_text()
    names = set(re.findall(r"^export (?:type|interface|class|function|enum|const) (\w+)", text, re.M))
    for group in re.findall(r"^export (?:type )?\{([^}]+)\}", text, re.M):
        names.update(name.strip().split()[-1] for name in group.split(",") if name.strip())
    for path in re.findall(r'^export (?:type )?\* from "([^"]+)"', text, re.M):
        base = module.parent / path
        target = next(file for file in (base.with_suffix(".ts"), base.with_suffix(".tsx"), base / "index.ts")
                      if file.is_file())
        names.update(exports(target))
    return names


def test_public_entries_and_reader_contract() -> None:
    entries = json.loads((PACKAGE / "package.json").read_text())["exports"]
    api = (DOCS / "api.md").read_text()
    assert "./source/*" in api
    names = set().union(*(exports(PACKAGE / file) for key, file in entries.items() if key != "./source/*"))
    documented = set(re.findall(r"`(\w+)`", api))
    assert names and not names - documented, names - documented

    contract = (SRC / "contract.ts").read_text()
    reads = contract.split("type Reads = {")[1].split("\n};")[0]
    operations = re.findall(r"^  (\w+): \[.*?, (\w+)(?:\[\]| \| null)?\];", reads, re.M)
    assert len(operations) == len(re.findall(r"^  \w+:", reads, re.M)) > 0
    for key, result in operations:
        assert re.search(rf"^\| `{key}` \| [^|]+ \| .*`{result}`", api, re.M), (key, result)
    props = (SRC / "shared/Diagram.tsx").read_text().split("type DiagramProps = {")[1].split("\n};")[0]
    fields = set(re.findall(r"^  (\w+)\??[:(]", props + "\n" + contract.split("type Single")[0], re.M))
    handle = contract.split("type DiagramHandle = {")[1].split("\n};")[0]
    fields.update(re.findall(r"^  (\w+)\(", handle, re.M))
    for text in ((SRC / "model/diagramSelection.ts").read_text(), contract.split("export type Command")[1].split(
        "export type DiagramHandle")[0]):
        fields.update(re.findall(r'"(\w+)"', text))
    for field in fields:
        assert re.search(rf"\b{field}\b", api), field
    print(f"Documented all {len(names)} public names and {len(operations)} operations")


def test_setting_defaults() -> None:
    api = (DOCS / "api.md").read_text()
    table = api.split("## Settings and defaults")[1].split("## Commands")[0]
    described = {(name, default) for names, default in re.findall(r"^\| ([^|]+) \| `([^`]+)` \|", table, re.M)
                 for name in re.findall(r"`(\w+)`", names)}
    expected = {("paint", "domains"), ("paint_diff", "changes"), ("opened", "[]")}
    pattern = r'usePageSetting(?:<[^>]+>)?\((ofView\()?"(\w+)"\)?, ("[^"]+"|true|false|null|\[\])\)'
    for path in SRC.rglob("*.ts*"):
        if ".test." in path.name:
            continue
        for per_view, key, fallback in re.findall(pattern, path.read_text()):
            expected.add((key, fallback.strip('"')))
            if per_view:
                expected.add(("physical_" + key, fallback.strip('"')))
    assert described == expected
    assert 'return diff ? "changes" : "domains"' in (SRC / "lib/erdPaint.ts").read_text()
    assert "events port open" in table and "resources in physical One" in table
    panel = (SRC / "panel/DiagramPanel.tsx").read_text()
    assert 'prefix = "diagram"' in panel and "default `diagram`" in api
    assert "active = true" in panel and "`active` defaults to true" in api
    print(f"Checked {len(expected)} setting defaults")


def test_published_links() -> None:
    overview = PACKAGE / "README.md"
    index = ROOT / "docs/README.md"
    links = 0
    for page in [index, overview, *DOCS.rglob("*.md")]:
        if page.name.endswith(".ru_draft.md"):
            continue
        text = page.read_text()
        if page == index:
            text = text.split("## Diagrams\n")[1].split("\n## ")[0]
        if page in (index, overview):
            for guide in ("setup", "api", "maxitor", "adding-a-diagram"):
                assert f"docs/{guide}.md)" in text
        for link in re.findall(r"\]\(([^) ]+)\)", text):
            if "://" in link:
                continue
            filename, _, fragment = unquote(link).partition("#")
            target = (page.parent / filename).resolve() if filename else page
            assert target.is_relative_to(PACKAGE) and target.is_file(), (page, link)
            if fragment:
                titles = re.findall(r"^#+ (.*)$", target.read_text(), re.M)
                assert fragment in [re.sub(r"[^\w -]", "", title.lower()).replace(" ", "-") for title in titles]
            links += 1
    print(f"Verified {links} internal links")


def test_release_pins_and_examples() -> None:
    setup = (DOCS / "setup.md").read_text()
    release = json.loads((PACKAGE / "release.json").read_text())
    for pin in (release, json.loads((ROOT / "tests/shared_diagrams/r2.lock.json").read_text())):
        assert f"| {pin['version']} | `{pin['sha256']}`" in setup
    examples = (DOCS / "examples/guide.test.tsx").read_text()
    cases = re.findall(r'^it\("([^"]+)"', examples, re.M)
    rows = dict(re.findall(r"^\| ([^|]+) \| ([^|]+) \|$", setup.split("### Expected results")[1].split("\n## ")[0], re.M))
    rows.pop("Example")
    rows.pop("---")
    assert cases and set(cases) == set(rows)
    for case, body in zip(cases, examples.split('\nit("')[1:], strict=True):
        assert len(rows[case].split()) >= 6 and "expect(" in body
        for count in re.findall(r"\.toHaveLength\((\d+)\)", body):
            assert re.search(rf"\b{count}\b", rows[case])
    for name in ("families", "interactions", "guide.test"):
        assert f"](examples/{name}.tsx)" in setup
    print(f"Matched {len(cases)} executable examples to their expected results")


def test_invitation_walkthrough() -> None:
    guide = (DOCS / "adding-a-diagram.md").read_text()
    checks = {
        "src/model/diagramSelection.ts": "lifecycle_fsm",
        "src/contract.ts": "lifecycle: [Single & { id: string }, LifecycleFiniteAutomatonPayload]",
        "src/shared/Diagram.tsx": 'case "lifecycle_fsm": return <LifecycleFsmViewer',
        "src/shared/reads.ts": 'read("lifecycle", { id, side })',
        "src/lib/lifecycleDiff.ts": "function loadLifecycleDiff",
        "src/lifecycle/LifecycleFsmViewer.tsx": "buildLifecycleFsmDotSource(drawn",
        "tests/lifecycle.test.ts": "added: 1, changed: 1",
        "tests/contract.test.ts": "drops late cache hits",
        "docs/examples/families.tsx": ":lifecycle:status",
    }
    for path, snippet in checks.items():
        assert Path(path).name in guide and snippet in (PACKAGE / path).read_text(), path
    viewer = ROOT / "packages/maxitor/maxitor-web/client/src/api/diagramReader.ts"
    assert "fetchLifecycleFiniteAutomaton(id, own(side))" in viewer.read_text()
    for item in ("InvitationCoreEntity", "fetchLifecycleFiniteAutomaton", "loadLifecycleDiff",
                 "release.mjs --write", "consumer", "one added transition", "one changed state", "zero removals"):
        assert item in guide
