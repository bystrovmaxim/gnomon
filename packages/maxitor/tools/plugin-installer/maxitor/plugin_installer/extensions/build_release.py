# packages/maxitor/tools/plugin-installer/maxitor/plugin_installer/extensions/build_release.py
"""Build at the final path. Only extra dependencies of extensions may need external resolution."""

import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from maxitor.plugin_installer.extensions.profile import Pin
from maxitor.plugin_installer.extensions.review import Release
from maxitor_plugin_sdk.extensions.wheel import verify_installed


def _run(command: list[str], directory: Path, operation: str) -> None:
    env = {
        "PATH": os.defpath,
        "HOME": str(directory),
        "PIP_CONFIG_FILE": os.devnull,
        "PIP_DISABLE_PIP_VERSION_CHECK": "1",
    }
    try:
        subprocess.run(
            command,
            check=True,
            cwd=directory,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=600,
        )
    except (OSError, subprocess.SubprocessError):
        raise ValueError(f"setup: {operation} failed") from None


def _python(candidate: Path) -> str:
    return str(candidate / "runtime/bin/python")


def pip_check(candidate: Path) -> None:
    """Use the candidate's own resolver and interpreter, never a host command."""
    _run([_python(candidate), "-I", "-m", "pip", "check"], candidate, "pip check")


def verify(candidate: Path, release: Release) -> None:
    """Check every pinned file and refuse unreviewed code in extension packages."""
    site = candidate / f"runtime/lib/python{sys.version_info.major}.{sys.version_info.minor}/site-packages"
    if site.resolve() != site or not site.is_dir():
        raise ValueError("setup: invalid candidate site-packages")
    for pin in (release.core, *release.dependencies):
        verify_installed(site, pin.data)
    for item in release.extensions:
        verify_installed(site, item.pin.data, package=item.wheel.package)


def _materialize(folder: Path, pin: Pin) -> str:
    path = folder / pin.wheel
    with path.open("xb") as stream:
        stream.write(pin.data)
    return str(path)


def build(candidate: Path, release: Release) -> None:
    """Install all pinned wheels locally, then resolve the extension set under exact file constraints."""
    _run([sys.executable, "-I", "-m", "venv", str(candidate / "runtime")], candidate, "isolated environment")
    install = [
        _python(candidate),
        "-I",
        "-m",
        "pip",
        "install",
        "--no-input",
        "--no-cache-dir",
        "--no-compile",
        "--disable-pip-version-check",
        "--only-binary=:all:",
    ]
    with TemporaryDirectory(dir=candidate) as temporary:
        inputs = Path(temporary)
        core = (release.core, *release.dependencies)
        paths = [_materialize(inputs, pin) for pin in core]
        _run([*install, "--no-index", "--no-deps", "--force-reinstall", *paths], inputs, "pinned maxitor[core] install")
        if release.extensions:
            constraints = inputs / "pins.txt"
            constraints.write_text(
                "".join(f"{pin.package} @ {Path(path).as_uri()}\n" for pin, path in zip(core, paths, strict=True)),
                encoding="utf-8",
            )
            extensions = [_materialize(inputs, item.pin) for item in release.extensions]
            names = ", ".join(item.pin.package for item in release.extensions)
            _run([*install, "--constraint", str(constraints), *extensions], inputs, f"dependencies of {names}")
    verify(candidate, release)
    pip_check(candidate)
