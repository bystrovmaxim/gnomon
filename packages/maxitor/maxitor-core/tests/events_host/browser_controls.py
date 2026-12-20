"""Add local-only commands to the newly named private browser fixtures before evidence is built."""

import re
import shutil
from pathlib import Path


def install_controls(source: Path, *, writer: bool) -> None:
    kind = "writer" if writer else "observer"
    if not re.fullmatch(rf"optional_{kind}_[0-9a-f]{{10}}", source.name):
        raise ValueError("Expected a private browser release")
    app = source / "app.py"
    text = app.read_text()
    if writer:
        original = "        async with runtime:\n            yield"
        replacement = "        async with runtime:\n            _app.state.sender = runtime.sender\n            yield"
    else:
        original = "from maxitor_plugin_sdk.events.handled_events import receive"
        replacement = "from .browser_control import receive"
    if text.count(original) != 1:
        raise ValueError("The event fixture entry point changed")
    shutil.copyfile(Path(__file__).parent / "fixtures" / f"browser_{kind}.py", source / "browser_control.py")
    app.write_text(text.replace(original, replacement))
