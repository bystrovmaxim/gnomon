"""The fixture consumers see only the public Notes graph and the SDK."""

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FIXTURES = ROOT / "events_host/fixtures"


def test_ordinary_release_contracts():
    # Discover the subscriber in its own interpreter, as the installer does.
    result = subprocess.run(
        [sys.executable, str(FIXTURES / "check_observer.py")],
        cwd=FIXTURES,
        env={**os.environ, "PYTHONPATH": str(FIXTURES)},
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout.splitlines()[-1]) == ["drop", "fix", "mixed", "older", "original", "reverse"]
