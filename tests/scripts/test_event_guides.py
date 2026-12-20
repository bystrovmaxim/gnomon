"""Verify the event walkthrough against release inputs, rather than a second handwritten catalog."""

import json
import re
import runpy
import tomllib
from pathlib import Path
from string import Template
from urllib.parse import unquote

import yaml
from maxitor_plugin_sdk.events.projection import project

ROOT = Path(__file__).resolve().parents[2]
PACKAGES = ROOT / "packages"
GUIDE = ROOT / "docs/extensions/events"
CORE = PACKAGES / "maxitor/maxitor-core/maxitor/core"
SPECS = ROOT / "specs/091-plugin-events"
HOST = CORE.parents[1] / "tests/events_host"
OPTIONAL = ROOT / "specs/094-optional-event-subscriptions"
PAGES = ("setup", "plugins", "operations", "journal")


def test_routes_from_documentation_index() -> None:
    assert "](extensions/events/index.md)" in (ROOT / "docs/README.md").read_text()
    index = (GUIDE / "index.md").read_text()
    for name in PAGES:
        assert f"]({name}.md)" in index
    for page in [*(GUIDE / f"{name}.md" for name in (*PAGES, "index")),
                 ROOT / "docs/plugins/tutorial/17-depending-on-another-plugin.md"]:
        prose = re.sub(r"^```.*?^```$", "", page.read_text(), flags=re.M | re.S)
        for link in re.findall(r"\]\(([^) ]+)\)", prose):
            if "://" in link:
                continue
            path, _, anchor = unquote(link).partition("#")
            target = page.parent / path if path else page
            assert target.exists(), (page.name, link)
            if anchor and target.suffix == ".md":
                titles = re.findall(r"^#+ (.+)$", target.read_text(), re.M)
                assert anchor in {re.sub(r"[^\w -]", "", t.lower()).replace(" ", "-") for t in titles}, link


def test_operator_uses_the_shipped_profile_and_both_installation_modes() -> None:
    setup = (GUIDE / "setup.md").read_text()
    profile, = re.findall(r"```yaml\n(sockets:.*?\n)```", setup, re.S)
    grant = yaml.safe_load(profile)
    passport = yaml.safe_load((PACKAGES / "maxitor-extension-events/src/maxitor_events/maxitor-extension.yaml").read_text())
    sockets = yaml.safe_load((CORE / "extension-sockets.yaml").read_text())["sockets"]
    assert grant["sockets"] == passport["sockets"]
    for key, rights in grant["sockets"].items():
        assert set(rights) == set(sockets[key]["rights"])
        assert sockets[key]["consumers"] == [passport["id"]]
    stand = runpy.run_path(str(ROOT / "scripts/core_stand_events.py"))
    assert grant == {"sockets": stand["GRANTS"], "settings": stand["SETTINGS"]}
    settings = runpy.run_path(str(PACKAGES / "maxitor-extension-events/src/maxitor_events/settings.py"))
    assert set(grant["settings"]) == {s["name"] for s in passport["settings"]} == set(settings["BOUNDS"])
    settings["validate"](grant["settings"])
    for mode in ("events", "empty"):
        assert f'maxitor setup --profile "$RUN_DIR/{mode}.yaml"' in setup
    assert f"maxitor_extension_events-{passport['version']}-py3-none-any.whl" in setup
    assert "maxitor-core worker events" in setup
    assert "extensions: []" in setup


def test_example_edit_uses_only_fields_from_the_writer_graph() -> None:
    guide = (GUIDE / "journal.md").read_text()
    source = PACKAGES / "maxitor-plugin-template"
    version = tomllib.loads((source / "pyproject.toml").read_text())["project"]["version"]
    contract = project(json.loads((source / "graph.json").read_bytes()), version)
    event = contract["catalog"][contract["producer"] + ":NoteEditedEvent"]
    examples = [json.loads(block) for block in re.findall(r"```json\n(.*?)\n```", guide, re.S)]
    edit, = (example for example in examples if "editor_id" in example)
    assert set(edit) == set(event["payload"]["properties"])
    assert not event["pairs"] and "NoteEditedEvent" in guide
    assert "task_id" in guide and "InvitationAcceptedEvent" in guide


def test_author_walkthrough_matches_passports_and_actions() -> None:
    source = PACKAGES / "maxitor-plugin-template/src/maxitor_notes"
    guide = (GUIDE / "plugins.md").read_text()
    notes, core, overlap = [
        yaml.safe_load(text) for text in re.findall(r"```yaml\n((?:requires|events):.*?)\n```", guide, re.S)
    ]
    passport = yaml.safe_load((source / "maxitor-plugin.yaml").read_text())
    assert notes == {key: passport[key] for key in ("requires", "dependencies", "events")}
    assert core["events"] == yaml.safe_load((CORE / "maxitor-core.yaml").read_text())["events"]
    observer = CORE.parents[1] / "tests/events_host/fixtures/notes_observer/maxitor-plugin.yaml"
    rename = yaml.safe_load(observer.read_text())["events"]["receives"][1]
    assert overlap["events"]["receives"] == [rename, {**rename, "events": "any"}]
    actions = [
        source / "actions/add_item_action.py", source / "actions/rename_item_action.py",
        CORE / "actions/submit_events_action.py", PACKAGES / "maxitor-extension-events/src/maxitor_events/actions/accept_events_action.py",
    ]
    for path in actions:
        name, = re.findall(r"^class (\w+Action)\(", path.read_text(), re.M)
        assert f"[{name}]" in guide
    for snippet, path in zip(re.findall(r"```python\n(.*?)\n```", guide, re.S),
                             (actions[0], source / "actions/invitation_accepted_action.py"), strict=True):
        for line in snippet.splitlines():
            if line.strip():
                assert line.strip() in path.read_text(), (path.name, line)


def test_history_sizes_and_faults_cite_the_recorded_runs() -> None:
    operations = (GUIDE / "operations.md").read_text()
    journal = (GUIDE / "journal.md").read_text()
    cases = re.findall(r"^\| (\d+) \|", operations, re.M)
    assert list(map(int, cases)) == list(range(1, 19))
    assert "phase-8-evidence.json" in operations
    assert "phase-9-capacity.json" in journal
    data = json.loads((SPECS / "phase-10-history.json").read_text())
    for sample in data["history"]:
        assert f'| {sample["count"]} | {sample["bar_bytes"]} |' in journal


def test_evidence_map_covers_every_task_including_release_checks() -> None:
    plan = (SPECS / "tasks.md").read_text()
    checklist = re.findall(r"^- \[[xX ]\] T(\d{3})\b", plan, re.M)
    table = plan.split("## Requirements and evidence\n")[1].split("\n## ")[0]
    covered = set()
    for row in table.splitlines():
        if not row.startswith(("| FR-", "| [Release checks]")):
            continue
        for column in row.split("|")[2:4]:
            for first, last in re.findall(r"T(\d{3})(?:[–-]T(\d{3}))?", column):
                covered.update(range(int(first), int(last or first) + 1))
    assert len(checklist) == len(set(checklist))
    assert covered == set(map(int, checklist)) == set(range(1, 143))


def test_optional_declarations_match_the_checked_observer_and_grouped_release() -> None:
    guide = (GUIDE / "plugins.md").read_text()
    declarations = re.findall(r"```yaml\n((?:passport: 6|- from:).*?)\n```", guide, re.S)
    separate, grouped = map(yaml.safe_load, declarations)
    build = runpy.run_path(str(HOST / "optional_build.py"))
    fixture = build["FIXTURES"] / "optional_observer/src/optional_observer/maxitor-plugin.yaml"
    observer = yaml.safe_load(fixture.read_text())
    assert separate == {key: observer[key] for key in ("passport", "sdk", "requires", "dependencies", "events")}
    # The grouping exercise changes only the writer identity to test two different sets of offers.
    build["_declare"](observer, "grouped")
    rule, = observer["events"]["receives"]
    assert grouped == [{**rule, "from": build["NOTES"]}]
    labels = (CORE.parents[1] / "web/lib/eventAccess.ts").read_text()
    for label in ("Waiting for verification.", "Administrator approval is required.",
                  "The source version is outside the accepted range.", "All events are required by this rule."):
        assert label in labels and label in guide


def test_optional_checks_use_the_standalone_project_and_separate_browser_evidence() -> None:
    setup = (GUIDE / "setup.md").read_text()
    quickstart = (OPTIONAL / "quickstart.md").read_text()
    assert 'export OBSERVER="$CORE/tests/events_host/fixtures/optional_observer"' in setup
    checks = [line for line in quickstart.splitlines() if 'plugin check "$OBSERVER"' in line]
    assert len(checks) == 2 and "--event-catalog" not in checks[0] and "--event-catalog" in checks[1]
    assert [line for line in setup.splitlines() if 'plugin check "$OBSERVER"' in line] == checks
    for word in ("standalone", "mixed", "required", "io.test.optional-writer", "`pending`", "`compatible`"):
        assert word in setup
    for action in ("prepare", "run", "start", "check", "stop"):
        prefix = f'uv run --frozen --extra dev python "$HOST" {action} '
        command, = (line for line in quickstart.splitlines() if line.startswith(prefix))
        assert command in setup.splitlines()
    browser = "node packages/maxitor/maxitor-core/web/scripts/check-core.mjs --optional-events"
    evidence = (OPTIONAL / "verification.md").read_text()
    for page in (quickstart, setup, evidence):
        assert browser in page and "scripts/check_before_pr.sh" in page


def test_focused_commands_cover_each_assigned_file_once_in_its_phase() -> None:
    tasks = dict(re.findall(r"^- \[.\] T(\d+) (.*)$", (OPTIONAL / "tasks.md").read_text(), re.M))
    quickstart = (OPTIONAL / "quickstart.md").read_text()
    paths = dict(re.findall(r"^export (\w+)=(packages/[\w/-]+)$", quickstart, re.M))
    commands = quickstart.split("## Focused checks")[1].split("```bash")[1].split("```")[0]
    groups = re.split(r"^# \d+\. .*?$", commands, flags=re.M)[1:]
    for group, numbers in zip(groups, (range(2, 6), range(11, 16), range(29, 35)), strict=True):
        lines = [tasks[f"{number:03}"] for number in numbers]
        expected = re.findall(r"`([\w./-]+\.(?:py|ts))`", " ".join(lines))
        files = re.findall(r"[\w./-]+\.(?:py|ts)\b", Template(group).substitute(paths))
        assert all((ROOT / name).is_file() for name in expected)
        assert sorted(files) == sorted(set(expected))


def test_optional_timeline_and_recovery_paths() -> None:
    operations = (GUIDE / "operations.md").read_text()
    journal = " ".join((GUIDE / "journal.md").read_text().split())
    for page in (operations, (GUIDE / "plugins.md").read_text()):
        for step in ("10:00", "10:10", "10:15", "10:20", "[0, 1, 0, 1]", "replay_copies"):
            assert step in page
    for step in ("Three pending deliveries", "Review again", "Skip further delivery attempts",
                 "Recent outcomes", "Access revoked", "Access period ended", "HTTP 409"):
        assert step in operations
    assert "withdrawing journal access leaves an active observer running" in journal
    assert "A new journal approval starts a fresh interval" in journal


def test_current_guides_allow_optional_event_sources() -> None:
    plugins = ROOT / "docs/plugins"
    pages = [*(GUIDE / f"{name}.md" for name in (*PAGES, "index")),
             *(plugins / f"{name}.md" for name in ("compatibility", "concept", "core-api", "responsibilities")),
             plugins / "tutorial/17-depending-on-another-plugin.md",
             PACKAGES / "maxitor-plugin-sdk/README.md", PACKAGES / "maxitor-extension-events/README.md"]
    retired = re.compile(
        r"optional (?:provider|dependency)(?: [\w.-]+)? cannot supply a subscription|"
        r"event subscriptions still require a mandatory dependency|"
        r"ordinary subscription (?:may|can) name the core or a required direct plugin\.", re.I
    )
    for page in pages:
        assert not retired.search(" ".join(page.read_text().split())), page
