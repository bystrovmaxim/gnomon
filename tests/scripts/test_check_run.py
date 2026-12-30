# tests/scripts/test_check_run.py
"""The check run's last step, its selectors and its sign-off: each context sees its own rows, and only a proved commit is reported."""

from __future__ import annotations

import importlib.util
import json
import os
import shutil
import subprocess
import sys
from dataclasses import replace
from itertools import permutations
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]


def _runner() -> ModuleType:
    """``scripts/check_run.py`` as a module; it is a script, not a package."""
    spec = importlib.util.spec_from_file_location("check_run", REPO_ROOT / "scripts" / "check_run.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["check_run"] = module
    spec.loader.exec_module(module)
    return module


def _run(tmp_path: Path, first: str) -> tuple[ModuleType, dict, Path]:
    """Run two steps — ``first`` and a slower ``true`` — then a last step that leaves a mark when it runs."""
    runner = _runner()
    mark = tmp_path / "ran"
    steps = (
        runner.Step("first", first, "a"),
        runner.Step("slow", "sleep 0.3", "a"),
        runner.Step("last", f"touch {mark}", "b", only_if_all_passed=True),
    )
    results: dict = {}
    runner._run_all(tmp_path, 4, results, steps)
    return runner, results, mark


def test_the_last_step_runs_after_a_green_run(tmp_path: Path) -> None:
    """Every other step passed: the last step runs, and it ran after the slowest of them."""
    _, results, mark = _run(tmp_path, "true")
    assert mark.exists()
    assert results["last"].ok and not results["last"].skipped
    assert list(results) == ["first", "slow", "last"]


def test_the_last_step_is_skipped_after_a_failure(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """A step failed: the last step does not run, and it is neither OK nor FAIL."""
    _, results, mark = _run(tmp_path, "false")
    assert not mark.exists()
    last = results["last"]
    assert (last.ok, last.failed, last.line("last")) == (False, False, "SKIPPED last: 1 step(s) failed")
    assert "SKIPPED last: 1 step(s) failed" in capsys.readouterr().out


def _names(steps: tuple) -> set[str]:
    """The names of a selected set of steps."""
    return {step.name for step in steps}


def test_local_run_drops_the_packaging_steps() -> None:
    """The local full run selects no build and no install smoke; the network steps are CI only."""
    runner = _runner()
    names = _names(runner._select(runner.STEPS, "local", False, None, None))
    assert not any(name.startswith("Build wheel/sdist") for name in names)
    assert "Packaging wheel install smoke" not in names


def test_ci_checks_drops_browser_and_packaging() -> None:
    """The checks job keeps the graph check and drops the browser and the packaging rows."""
    runner = _runner()
    names = _names(runner._select(runner.STEPS, "ci", False, None, "packaging"))
    assert "Maxitor client: the same layout in three engines" not in names
    assert not any(name.startswith("Build wheel/sdist") for name in names)
    assert "Graph files (graph-builder check)" in names


def test_ci_checks_diagram_evidence_without_running_gpu_timings() -> None:
    """Keep the comparison and verdict tests in the ordinary checks job."""
    runner = _runner()
    steps = runner._select(runner.STEPS, "ci", False, None, "packaging")
    assert sum("pytest tests/shared_diagrams" in step.command for step in steps) == 1
    assert not any("check-diagrams.py measure" in step.command for step in steps)


EXAMPLES = "Examples: scripts, notebooks, pages, links"


def test_the_checks_jobs_leave_the_examples_to_their_job() -> None:
    """CI's Checks jobs drop both the packaging and the examples, and keep the rest."""
    runner = _runner()
    names = _names(runner._select(runner.STEPS, "ci", False, None, ("packaging", "examples")))
    assert EXAMPLES not in names
    assert not any(name.startswith("Build wheel/sdist") for name in names)
    assert "Graph files (graph-builder check)" in names


def test_skip_group_may_be_given_more_than_once() -> None:
    """The command line collects every --skip-group it is given."""
    options = _runner()._parser().parse_args(["--skip-group", "packaging", "--skip-group", "examples"])
    assert options.skip_group == ["packaging", "examples"]


def test_the_fast_mode_is_refused() -> None:
    """The closing run is CI's, so no cheaper local run exists."""
    runner = _runner()
    with pytest.raises(SystemExit):
        runner._parser().parse_args(["--fast"])


def test_the_full_run_keeps_the_speed_tests() -> None:
    """Only CI leaves the speed tests out."""
    runner = _runner()
    full = runner._select(runner.STEPS, "local", False, None, None)
    assert not any("not benchmark" in step.command for step in full)


def _ruff_rows(rows: tuple) -> list:
    """The rows of a selection that run Ruff."""
    return [step for step in rows if "ruff" in step.command or "task lint" in step.command]


def test_one_ruff_row_in_every_selection() -> None:
    """Fixing and linting are one step locally and in CI."""
    runner = _runner()
    for where in ("local", "ci"):
        assert [step.name for step in _ruff_rows(runner._select(runner.STEPS, where, False, None, None))] == [
            "Ruff auto-fix"
        ]


def test_ruff_fixes_locally() -> None:
    """The full run on a machine fixes what it can."""
    runner = _runner()
    assert "--fix" in _ruff_rows(runner._select(runner.STEPS, "local", False, None, None))[0].command


def test_ruff_in_ci_reports_and_never_changes_the_tree() -> None:
    """CI must not rewrite files, and this is the only Ruff check a pull request gets."""
    runner = _runner()
    command = _ruff_rows(runner._select(runner.STEPS, "ci", False, None, None))[0].command
    assert "ruff check" in command
    assert "--fix" not in command
    assert "packages/ tests/ scripts/" in command


def test_the_browsers_run_only_locally() -> None:
    """A CI machine has no graphics card, so no CI selection holds a browser row; the local run holds it, with no system libraries asked for."""
    runner = _runner()
    assert not any(step.browser for step in runner._select(runner.STEPS, "ci", False, None, None))
    browsers = [step for step in runner._select(runner.STEPS, "local", False, None, None) if step.browser]
    assert len(browsers) == 2
    assert all("--with-deps" not in step.command for step in browsers)
    assert sum("check-event-log.mjs" in step.command for step in browsers) == 1


def test_only_browser_includes_the_client_build_it_needs() -> None:
    """The browser selector carries the client build, which the layout check reads."""
    runner = _runner()
    names = _names(runner._select(runner.STEPS, "ci", True, None, None))
    assert "Maxitor client: npm ci and Vite build" in names
    assert "Maxitor client: the same layout in three engines" in names
    assert "Maxitor core: Event Log delivery and history" in names


def test_only_group_packaging_keeps_the_build_and_its_smoke() -> None:
    """Packaging builds Maxitor, the SDK and each example before testing their wheels."""
    runner = _runner()
    rows = {step.name: step for step in runner._select(runner.STEPS, "ci", False, "packaging", None)}
    builds = (
        "Build wheel/sdist (packages/maxitor)",
        "Build wheel/sdist (packages/maxitor-plugin-sdk)",
        "Build wheel/sdist (packages/maxitor-plugin-template)",
        "Build wheel/sdist (packages/maxitor-plugin-event-log)",
        "Build wheel/sdist (packages/maxitor-plugin-dashboard)",
        "Build wheel/sdist (packages/maxitor-plugin-diagram-a)",
        "Build wheel/sdist (packages/maxitor-plugin-diagram-b)",
        "Build wheel/sdist (packages/maxitor-extension-events)",
    )
    assert set(rows) == {*builds, "Packaging wheel install smoke"}
    assert rows["Packaging wheel install smoke"].after == builds
    # This extension is deliberately outside the uv workspace.
    assert "--package" not in rows[builds[-1]].command
    assert "packages/maxitor-extension-events" in rows[builds[-1]].command.split()


def _graph_rows(runner, graph_file: Path) -> tuple:
    """The table's own two graph rows, with commands that write and read ``graph_file``: only their order is under test."""
    check, write = "Graph files (graph-builder check)", "Graph files (graph-builder write)"
    rows = {step.name: step for step in runner.STEPS}
    return (
        replace(rows[write], command=f"echo current > {graph_file}"),
        replace(
            rows[check],
            command=f"grep -q current {graph_file}",
            after=tuple(a for a in rows[check].after if a == write),
        ),
    )


def test_a_stale_graph_file_is_rewritten_on_a_green_run(tmp_path: Path) -> None:
    """The write comes before the check, so a stale file is rewritten and the run stays green."""
    runner = _runner()
    graph_file = tmp_path / "graph.json"
    graph_file.write_text("stale\n", encoding="utf-8")
    results: dict = {}
    runner._run_all(tmp_path, 4, results, (runner.Step("good", "true", "a"), *_graph_rows(runner, graph_file)))
    assert all(result.ok for result in results.values()), {name: result.line(name) for name, result in results.items()}
    assert graph_file.read_text(encoding="utf-8") == "current\n"


def test_the_graph_check_runs_even_after_a_failure(tmp_path: Path) -> None:
    """A failure elsewhere skips the write, and the check still runs and reports the stale file."""
    runner = _runner()
    graph_file = tmp_path / "graph.json"
    graph_file.write_text("stale\n", encoding="utf-8")
    results: dict = {}
    runner._run_all(tmp_path, 4, results, (runner.Step("bad", "false", "a"), *_graph_rows(runner, graph_file)))
    assert results["Graph files (graph-builder write)"].skipped
    assert results["Graph files (graph-builder check)"].failed
    assert graph_file.read_text(encoding="utf-8") == "stale\n"


def test_the_graph_check_has_no_write_to_wait_for_in_ci() -> None:
    """CI selects no write, so the check does not wait for one."""
    runner = _runner()
    rows = runner._select(runner.STEPS, "ci", False, None, "packaging")
    assert next(step for step in rows if step.name == "Graph files (graph-builder check)").after == (runner.AUTO_FIX,)


def test_plugin_frontend_builds_share_one_builder_directory() -> None:
    """The plugin builds share a directory and must be mutually exclusive in either order."""
    runner = _runner()
    for where in ("local", "ci"):
        steps = runner._select(runner.STEPS, where, False, None, "packaging")
        template = next(step for step in steps if "plugin build packages/maxitor-plugin-template" in step.command)
        event_log = next(step for step in steps if "plugin build packages/maxitor-plugin-event-log" in step.command)
        dashboard = next(step for step in steps if "plugin build packages/maxitor-plugin-dashboard" in step.command)
        for active, waiting in permutations((template, event_log, dashboard), 2):
            ended = {runner.AUTO_FIX}
            assert runner._ready(active, ended, [], steps)
            assert not runner._ready(waiting, ended, [SimpleNamespace(step=active)], steps)
            assert runner._ready(waiting, ended | {active.name}, [], steps)


def test_dashboard_is_covered_once_by_the_standard_batches() -> None:
    runner = _runner()
    for where in ("local", "ci"):
        steps = runner._select(runner.STEPS, where, False, None, None)
        commands = [step.command for step in steps]
        for package in ("maxitor-plugin-dashboard", "maxitor/maxitor-core"):
            assert sum(f"pytest packages/{package}/tests/" in command for command in commands) == 1
        assert sum("maxitor-plugin-dashboard/web" in c and "npm run typecheck" in c for c in commands) == 1
        assert not any("check-optional-plugins.mjs" in c or "check-core.mjs" in c for c in commands)


def test_reference_migration_runs_once_outside_the_browser_and_packaging_jobs() -> None:
    runner = _runner()
    script = "packages/maxitor/maxitor-core/tests/reference_registry_postgres.py"
    assert (REPO_ROOT / script).is_file()
    for where in ("local", "ci"):
        steps = runner._select(runner.STEPS, where, False, None, "packaging")
        assert sum(script in step.command for step in steps) == 1
        assert not any("events_host.stand" in step.command or "check-references.mjs" in step.command for step in steps)


def test_removal_postgres_cases_run_once_and_private_journeys_stay_separate() -> None:
    runner = _runner()
    path = "packages/maxitor/maxitor-core/tests/removal_registry_postgres.py"
    assert (REPO_ROOT / path).is_file()
    for where in ("local", "ci"):
        steps = runner._select(runner.STEPS, where, False, None, "packaging")
        cases = [step.command.partition(path)[2].strip() for step in steps if path in step.command]
        assert sorted(cases) == ["", "--batch", "--worker"]
        assert not any("events_host/stand.py" in step.command or "check-removal.mjs" in step.command for step in steps)
        assert not any(path in step.command for step in runner._select(runner.STEPS, where, True, None, None))


def test_maxitors_build_waits_out_the_client_build() -> None:
    """Maxitor's sdist packs the client folder, so the two never overlap when one selection holds both."""
    runner = _runner()
    rows = runner._select(runner.STEPS, "ci", False, None, None)
    build = next(step for step in rows if step.name == "Build wheel/sdist (packages/maxitor)")
    assert build.not_during == ("Maxitor client: npm ci and Vite build",)


def _git_repo(tmp_path: Path, runner: ModuleType, monkeypatch: pytest.MonkeyPatch) -> str:
    """A repository of one commit standing in for this one, and the commit."""
    for arguments in (["init", "-q"], ["config", "user.email", "t@t"], ["config", "user.name", "t"]):
        subprocess.run(["git", *arguments], cwd=tmp_path, check=True)
    (tmp_path / "file").write_text("one\n", encoding="utf-8")
    subprocess.run(["git", "add", "file"], cwd=tmp_path, check=True)
    subprocess.run(["git", "commit", "-qm", "one"], cwd=tmp_path, check=True)
    monkeypatch.setattr(runner, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(runner, "RECEIPT_FILE", tmp_path / ".git" / "receipt.json")
    return subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=tmp_path, check=True, capture_output=True, text=True
    ).stdout.strip()


def test_a_green_run_on_one_commit_leaves_a_receipt(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The commit the tree was, from start to end, is what the receipt names."""
    runner = _runner()
    commit = _git_repo(tmp_path, runner, monkeypatch)
    runner._leave_receipt(commit, 35)
    assert json.loads(runner.RECEIPT_FILE.read_text(encoding="utf-8")) == {"commit": commit, "steps": 35}


@pytest.mark.parametrize("case", ["dirty from the start", "dirtied during the run", "another commit by the end"])
def test_no_receipt_when_the_tree_was_not_one_commit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, case: str
) -> None:
    """What ran was not the commit, so nothing is recorded: an auto-fix, a graph write or a new commit each change what was proved."""
    runner = _runner()
    commit = _git_repo(tmp_path, runner, monkeypatch)
    started_on = None if case == "dirty from the start" else commit
    if case != "another commit by the end":
        (tmp_path / "file").write_text("two\n", encoding="utf-8")
    else:
        subprocess.run(["git", "commit", "-qm", "two", "--allow-empty"], cwd=tmp_path, check=True)
    runner._leave_receipt(started_on, 35)
    assert not runner.RECEIPT_FILE.exists()


def _signed(runner: ModuleType, monkeypatch: pytest.MonkeyPatch, returncode: int = 0) -> list[list[str]]:
    """Stand in for ``gh`` and return where each call it got goes; no status leaves the test."""
    calls: list[list[str]] = []
    real_run = subprocess.run

    def run(command: list[str], **options: object) -> object:
        if command[0] != "gh":
            return real_run(command, **options)
        calls.append(command)
        return subprocess.CompletedProcess(command, returncode, "", "HTTP 422: No commit found for SHA")

    monkeypatch.setattr(runner.subprocess, "run", run)
    return calls


def test_sign_off_reports_the_proved_commit(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The status goes on the commit the receipt names, under the name the merge rule requires."""
    runner = _runner()
    commit = _git_repo(tmp_path, runner, monkeypatch)
    runner._leave_receipt(commit, 35)
    calls = _signed(runner, monkeypatch)
    assert runner.main(["--sign-off"]) == 0
    assert len(calls) == 1
    assert f"repos/{{owner}}/{{repo}}/statuses/{commit}" in calls[0]
    assert "state=success" in calls[0]
    assert "context=Local check run" in calls[0]


def test_sign_off_refuses_a_tree_with_uncommitted_changes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A receipt says nothing about changes made after it."""
    runner = _runner()
    commit = _git_repo(tmp_path, runner, monkeypatch)
    runner._leave_receipt(commit, 35)
    (tmp_path / "file").write_text("two\n", encoding="utf-8")
    calls = _signed(runner, monkeypatch)
    assert runner.main(["--sign-off"]) == 1
    assert calls == []


def test_sign_off_refuses_a_commit_the_run_did_not_prove(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """A new commit has no proof of its own until it is run."""
    runner = _runner()
    commit = _git_repo(tmp_path, runner, monkeypatch)
    runner._leave_receipt(commit, 35)
    subprocess.run(["git", "commit", "-qm", "two", "--allow-empty"], cwd=tmp_path, check=True)
    calls = _signed(runner, monkeypatch)
    assert runner.main(["--sign-off"]) == 1
    assert calls == []
    assert "no green browser run on record" in capsys.readouterr().out


def test_sign_off_refuses_with_no_receipt(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """No full green run, nothing to report."""
    runner = _runner()
    _git_repo(tmp_path, runner, monkeypatch)
    calls = _signed(runner, monkeypatch)
    assert runner.main(["--sign-off"]) == 1
    assert calls == []


def test_sign_off_fails_when_github_takes_no_status(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """An unpushed commit is refused by GitHub, and the run says so instead of claiming the mark."""
    runner = _runner()
    commit = _git_repo(tmp_path, runner, monkeypatch)
    runner._leave_receipt(commit, 35)
    _signed(runner, monkeypatch, returncode=1)
    assert runner.main(["--sign-off"]) == 1
    assert "is the commit pushed?" in capsys.readouterr().out


def test_only_the_whole_local_run_touches_the_receipt(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A narrow run proves less than the whole, so it neither leaves a receipt nor drops the one there is."""
    runner = _runner()
    commit = _git_repo(tmp_path, runner, monkeypatch)
    runner._leave_receipt(commit, 35)
    before = runner.RECEIPT_FILE.read_text(encoding="utf-8")
    monkeypatch.setattr(runner, "LOG_FILE", tmp_path / ".git" / "log.txt")
    monkeypatch.setattr(runner, "STEPS", (runner.Step("only", "true", "narrow"), runner.Step("other", "true", "wide")))
    assert runner.main(["--only-group", "narrow"]) == 0
    assert runner.RECEIPT_FILE.read_text(encoding="utf-8") == before
    assert runner.main([]) == 0
    assert json.loads(runner.RECEIPT_FILE.read_text(encoding="utf-8")) == {"commit": commit, "steps": 2}


def test_a_green_browser_run_alone_proves_the_commit(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """CI runs everything else, so the browsers are all a pull request has to run locally."""
    runner = _runner()
    commit = _git_repo(tmp_path, runner, monkeypatch)
    monkeypatch.setattr(runner, "LOG_FILE", tmp_path / ".git" / "log.txt")
    browser = runner.Step("engines", "true", "client", browser=True, home=runner.LOCAL)
    monkeypatch.setattr(runner, "STEPS", (browser, runner.Step("other", "false", "wide")))
    assert runner.main(["--only-browser"]) == 0
    assert json.loads(runner.RECEIPT_FILE.read_text(encoding="utf-8")) == {"commit": commit, "steps": 1}


def test_a_red_whole_run_drops_the_receipt_of_the_same_commit(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The latest whole run speaks for the commit: a red one takes back what an earlier green one said."""
    runner = _runner()
    commit = _git_repo(tmp_path, runner, monkeypatch)
    runner._leave_receipt(commit, 35)
    monkeypatch.setattr(runner, "LOG_FILE", tmp_path / ".git" / "log.txt")
    monkeypatch.setattr(runner, "STEPS", (runner.Step("bad", "false", "a"),))
    assert runner.main([]) == 1
    assert not runner.RECEIPT_FILE.exists()


def test_ci_does_not_wait_for_the_proof() -> None:
    """The merge rule requires the status itself, so no job spends minutes waiting for it."""
    workflow = (REPO_ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    assert "await-sign-off" not in workflow
    runner = _runner()
    with pytest.raises(SystemExit):
        runner._parser().parse_args(["--await-sign-off", "abc123"])


def _ci_workflow() -> dict:
    """Keep the GitHub Actions ``on`` key as text when reading YAML."""
    return yaml.load((REPO_ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8"), Loader=yaml.BaseLoader)


def test_design_system_runs_once_locally_and_leaves_browser_and_stand_checks_separate() -> None:
    runner = _runner()
    for where in ("local", "ci"):
        selected = runner._select(runner.STEPS, where, False, None, "packaging")
        checks = [step for step in selected if "scripts/check-design-system.mjs" in step.command]
        assert len(checks) == (1 if where == "local" else 0)
        if checks:
            assert checks[0].group == "static" and checks[0].after == (runner.AUTO_FIX,)
        assert sum(step.command == "node --test tests/scripts/design-system*.test.mjs" for step in selected) == 1
        assert all("check-core.mjs" not in step.command for step in selected)
    for browser, group in ((True, None), (False, "packaging")):
        narrow = runner._select(runner.STEPS, "ci", browser, group, None)
        assert not any("design-system" in step.command for step in narrow)


def test_design_system_pr_step_uses_full_pr_history_and_node_without_installing_the_apps() -> None:
    workflow = _ci_workflow()
    assert {"paths", "paths-ignore"}.isdisjoint(workflow["on"]["pull_request"])
    jobs = workflow["jobs"]
    changes = jobs["changes"]
    steps = changes["steps"]
    (checkout,) = (step for step in steps if step.get("uses", "").startswith("actions/checkout@"))
    (node,) = (step for step in steps if step.get("uses", "").startswith("actions/setup-node@"))
    assert checkout["with"]["fetch-depth"] == "0"
    assert checkout["with"]["ref"] == "${{ github.event.pull_request.head.sha }}"
    assert checkout["with"]["persist-credentials"] == "false"
    assert node["with"] == {"node-version": "22"}
    checks = [
        step
        for job in jobs.values()
        for step in job["steps"]
        if "scripts/check-design-system.mjs" in step.get("run", "")
    ]
    assert len(checks) == 1
    check = checks[0]
    assert check in steps and steps.index(checkout) < steps.index(node) < steps.index(check)
    assert check["env"]["BASE"] == "${{ github.event.pull_request.base.sha }}"
    for item in [changes, *steps]:
        assert "if" not in item and not item.get("continue-on-error")
    assert set(step.get("id") for step in steps if "run" in step) == {"diff", "design-system"}


def test_design_system_checks_the_same_inputs_and_propagates_text_only_failures(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Use a probe at the CLI boundary to exercise both launchers independently of the design rules."""
    runner = _runner()
    base = _git_repo(tmp_path, runner, monkeypatch)
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    (scripts / "check-design-system.mjs").write_text(
        """import { execFileSync } from 'node:child_process'
import assert from 'node:assert/strict'
const [flag, base] = process.argv.slice(2)
assert.equal(flag, '--base')
const file = execFileSync('git', ['diff', '--name-only', base + '...HEAD'], { encoding: 'utf8' }).trim()
console.log('checked', base, file)
if (file.startsWith('specs/') || file.startsWith('docs/')) process.exitCode = 1
""",
        encoding="utf-8",
    )
    subprocess.run(["git", "update-ref", "refs/remotes/origin/main", base], cwd=tmp_path, check=True)
    steps = {step["id"]: step["run"] for step in _ci_workflow()["jobs"]["changes"]["steps"] if "run" in step}
    (check,) = (step for step in runner.STEPS if "scripts/check-design-system.mjs" in step.command)
    monkeypatch.setattr(runner, "STEPS", (check, runner.Step("other", "false", "unselected")))
    monkeypatch.setattr(runner, "LOG_FILE", tmp_path / ".git" / "check.log")
    monkeypatch.delenv("GNOMON_DESIGN_BASE", raising=False)
    output = tmp_path / ".git" / "outputs"
    for file in ("docs/guide.md", "specs/ui/spec.md", "specs/ui/mockup/index.html", "packages/page.ts"):
        path = tmp_path / file
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("exercise", encoding="utf-8")
        subprocess.run(["git", "add", file], cwd=tmp_path, check=True)
        subprocess.run(["git", "commit", "-qm", "fixture"], cwd=tmp_path, check=True)
        head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=tmp_path, text=True).strip()
        env = dict(os.environ, BASE=base, HEAD=head, GITHUB_OUTPUT=str(output))
        output.write_text("", encoding="utf-8")
        subprocess.run(["bash", "-ec", steps["diff"]], cwd=tmp_path, env=env, check=True)
        code = file.startswith("packages/")
        assert output.read_text(encoding="utf-8").strip() == f"code={str(code).lower()}"
        pr = subprocess.run(
            ["bash", "-ec", steps["design-system"]], cwd=tmp_path, env=env, capture_output=True, text=True
        )
        expected = 0 if code else 1
        assert pr.returncode == expected and pr.stdout.strip() == f"checked {base} {file}", pr.stderr
        assert runner.main(["--only-group", "static"]) == expected
        target = os.environ.get("GNOMON_DESIGN_BASE", "origin/main")
        assert f"checked {target} {file}" in runner.LOG_FILE.read_text(encoding="utf-8")
        assert not runner.RECEIPT_FILE.exists()
        base = head
        monkeypatch.setenv("GNOMON_DESIGN_BASE", base)


def test_text_only_changes_skip_the_four_heavy_jobs() -> None:
    """Each heavy job names the ``changes`` job, so a text-only pull request does not run it."""
    jobs = _ci_workflow()["jobs"]
    assert jobs["changes"]["outputs"]["code"] == "${{ steps.diff.outputs.code }}"
    for job in ("checks", "checks-314", "packaging", "template-lower-bound"):
        assert jobs[job]["needs"] == "changes"
        assert jobs[job]["if"] == "needs.changes.outputs.code == 'true'"


def _pr_repo(tmp_path: Path) -> tuple[Path, Path]:
    """A repository pushed to a bare one, with the real script and a run that records how it was called."""
    origin, work = tmp_path / "origin.git", tmp_path / "work"
    subprocess.run(["git", "init", "-q", "--bare", str(origin)], check=True)
    subprocess.run(["git", "clone", "-q", str(origin), str(work)], check=True, capture_output=True)
    for arguments in (
        ["config", "user.email", "t@t"],
        ["config", "user.name", "t"],
        ["commit", "-qm", "one", "--allow-empty"],
        ["push", "-q", "origin", "HEAD"],
    ):
        subprocess.run(["git", *arguments], cwd=work, check=True)
    calls = tmp_path / "calls"
    scripts = work / "scripts"
    scripts.mkdir()
    (work / ".gitignore").write_text("scripts/\n", encoding="utf-8")
    shutil.copy(REPO_ROOT / "scripts" / "check_before_pr.sh", scripts / "check_before_pr.sh")
    (scripts / "run_checks_with_log.sh").write_text(f'echo "$*" >> {calls}\nexit ${{RUN_EXIT:-0}}\n', encoding="utf-8")
    subprocess.run(["git", "add", ".gitignore"], cwd=work, check=True)
    subprocess.run(["git", "commit", "-qm", "ignore"], cwd=work, check=True)
    subprocess.run(["git", "push", "-q", "origin", "HEAD"], cwd=work, check=True)
    return work, calls


def _calls(calls: Path) -> list[str]:
    """How the run was called, one entry per call; an empty string is the full run."""
    return calls.read_text(encoding="utf-8").splitlines() if calls.exists() else []


def test_before_pr_runs_the_browsers_then_signs_off(tmp_path: Path) -> None:
    """On a pushed commit: only what CI cannot run, and then its proof."""
    work, calls = _pr_repo(tmp_path)
    subprocess.run(["bash", "scripts/check_before_pr.sh"], cwd=work, check=True)
    assert _calls(calls) == ["--only-browser", "--sign-off"]


def test_before_pr_signs_nothing_after_a_red_run(tmp_path: Path) -> None:
    """A red run is reported with its own code, and no proof leaves."""
    work, calls = _pr_repo(tmp_path)
    run = subprocess.run(
        ["bash", "scripts/check_before_pr.sh"], cwd=work, check=False, env={**os.environ, "RUN_EXIT": "1"}
    )
    assert run.returncode == 1
    assert _calls(calls) == ["--only-browser"]


def test_before_pr_refuses_uncommitted_changes_before_the_run(tmp_path: Path) -> None:
    """The run would prove nothing, so it is not spent."""
    work, calls = _pr_repo(tmp_path)
    (work / "new").write_text("x\n", encoding="utf-8")
    run = subprocess.run(["bash", "scripts/check_before_pr.sh"], cwd=work, check=False, capture_output=True, text=True)
    assert (run.returncode, _calls(calls)) == (1, [])
    assert "uncommitted changes" in run.stdout


def test_before_pr_refuses_an_unpushed_commit_before_the_run(tmp_path: Path) -> None:
    """GitHub could not take the status, so the run is not spent."""
    work, calls = _pr_repo(tmp_path)
    subprocess.run(["git", "commit", "-qm", "two", "--allow-empty"], cwd=work, check=True)
    run = subprocess.run(["bash", "scripts/check_before_pr.sh"], cwd=work, check=False, capture_output=True, text=True)
    assert (run.returncode, _calls(calls)) == (1, [])
    assert "not pushed" in run.stdout


def test_component_tests_wait_for_the_core_node_dependencies() -> None:
    """A clean checkout cannot load TSX test helpers until npm ci has finished."""
    runner = _runner()
    steps = runner._select(runner.STEPS, "ci", False, None, None)
    core = "Maxitor core: the Next.js application builds"
    names = {
        "Plugin template: its pages' rules",
        "Maxitor core: the levels of the tree",
        "@maxitor/panel: the camera and the protocol",
    }
    ended = {step.name for step in steps} - names - {core}
    for step in steps:
        if step.name in names:
            assert not runner._ready(step, ended, [], steps), step.name
            assert runner._ready(step, ended | {core}, [], steps), step.name
