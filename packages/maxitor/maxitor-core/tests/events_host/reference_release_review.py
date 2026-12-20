"""Compare source review, fresh wheel admission and upgrade for the same private releases."""

import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

import yaml


def _author(root, project, evidence, extension):
    command = [root / "host/bin/maxitor", "plugin", "check", project, "--core", (root / "core-version").read_text().strip()]
    command.extend(["--extension", f"events={extension}"])
    for owner in evidence:
        command.extend(["--reference-owner", owner])
    result = subprocess.run(command, capture_output=True, text=True)
    message = result.stdout + result.stderr
    assert result.returncode in (0, 1), message[-400:]
    return result.returncode == 0, message


def _check_release(core, wheel, previous, notes, events):
    from maxitor.core.plugins.actions.check_version_action import VersionRejectedError, inspect
    from maxitor.core.plugins.wheel import WheelRefusedError, read_wheel
    from maxitor_plugin_sdk.compat import Change, PluginPassport, decide_change
    from maxitor_plugin_sdk.references import reference_status

    try:
        contents = read_wheel(wheel.read_bytes())
        candidate = PluginPassport.of(inspect(contents)[0])
    except (VersionRejectedError, WheelRefusedError) as error:
        # Both installation and handover reject a malformed release before compatibility is assessed.
        return False, False, str(error)
    install = decide_change(core, [notes], Change("install", candidate), extensions=[events])
    upgrade = decide_change(core, [notes, previous], Change("upgrade", candidate), extensions=[events])
    return not install, not upgrade, reference_status(candidate, candidate.references.uses[0], notes)


def review_releases(root, data, *, tasks, candidate):
    """Compare the installed author tool, wheel admission and reviewed replacement with identical evidence."""
    from maxitor.core.plugins.wheel import read_wheel
    from maxitor_plugin_sdk.compat import ExtensionRelease, PluginPassport
    from maxitor_plugin_sdk.core_target import select_core

    version = (root / "core-version").read_text().strip()
    (bundle,) = (root / "bundle").glob("maxitor-*.whl")
    core = select_core(version, bundle).passport
    extension = yaml.safe_load((root / "events.yaml").read_bytes())["extensions"][0]
    events = ExtensionRelease("events", extension["version"])
    owner = root / data["notes"]["wheel"]
    notes = PluginPassport.of(read_wheel(owner.read_bytes(), expected_sha256=data["notes"]["sha256"]).passport)
    accepted, text = _author(root, tasks, [], events.version)
    assert accepted and "unchecked (no owner evidence)" in text
    report = {"no_evidence": "unchecked"}
    with TemporaryDirectory(dir=root / "references") as work:
        for kind in ("tasks", "projects"):
            original = data["releases"][kind]
            path = root / original["wheel"]
            previous = PluginPassport.of(read_wheel(path.read_bytes(), expected_sha256=original["sha256"]).passport)
            cases = ("valid", "unknown_target", "incompatible_release")
            if kind == "tasks":
                cases += ("malformed", "indirect", "old_sdk")
            for case in cases:
                key = kind + "_" + case
                project, wheel = candidate(path.parent / "project", Path(work) / key, case)
                author, text = _author(root, project, [owner], events.version)
                install, upgrade, status = _check_release(core, wheel, previous, notes, events)
                valid = case == "valid"
                inactive = kind == "tasks" and case in ("unknown_target", "incompatible_release")
                assert author == install == upgrade == (valid or inactive), (key, author, install, upgrade, status, text[-300:])
                if valid or inactive:
                    expected = "compatible" if valid else "incompatible"
                    assert status == expected and f": {expected}" in text, (key, status, text[-300:])
                    if inactive:
                        assert "optional use inactive" in text
                elif case in ("unknown_target", "incompatible_release"):
                    assert status == "incompatible" and "dependency:" in text, (key, status, text[-300:])
                else:
                    expected = {"old_sdk": "SDK", "indirect": "direct dependency", "malformed": "references"}[case]
                    assert expected in text and expected in status, (key, status, text[-300:])
                report[key] = "compatible" if valid else "inactive" if inactive else "refused"
    return report
