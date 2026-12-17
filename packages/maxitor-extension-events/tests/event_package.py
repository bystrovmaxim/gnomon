"""Exercise the independently installable extension in its wheel layout."""

import subprocess
from pathlib import Path
from zipfile import ZipFile

import pytest
from maxitor_plugin_sdk.extensions.wheel import review


@pytest.fixture(scope="session")
def packaged(tmp_path_factory):
    root = Path(__file__).resolve().parents[1]
    output = tmp_path_factory.getbasetemp() / "event-wheel"
    if not output.exists():
        subprocess.run(["uv", "build", "-q", "--wheel", "-o", output, root], check=True)
        (wheel,) = output.glob("*.whl")
        candidate = review(wheel.read_bytes())
        assert candidate.passport.id == "events" and candidate.package == "maxitor_events"
        with ZipFile(wheel) as archive:
            archive.extractall(output)
    with pytest.MonkeyPatch.context() as patch:
        patch.syspath_prepend(output)
        yield output / "maxitor_events"
