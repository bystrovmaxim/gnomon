"""Fixture-only actors. Exchange credentials over stdin, never through argv or reports."""

import asyncio
import json
import os
import subprocess
import sys
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
PACKAGES = HERE.parents[3]
FIXTURES = HERE / "fixtures"


@dataclass
class Clock:
    now: datetime = field(default_factory=lambda: datetime.now(UTC))

    def advance(self, **interval):
        self.now += timedelta(**interval)
        return self.now


class Actor:
    def __init__(self, root, script, **request):
        paths = [
            root / "package",
            root / ("legacy" if script == "legacy.py" else "plugins"),
            HERE,
            FIXTURES,
            PACKAGES / "maxitor-extension-events/tests",
            PACKAGES / "maxitor-plugin-event-log/tests",
        ]
        env = {
            "PATH": os.environ["PATH"],
            "PYTHONPATH": os.pathsep.join(map(str, paths)),
            "PYTHONDONTWRITEBYTECODE": "1",
        }
        self.process = subprocess.Popen(
            [sys.executable, "-u", FIXTURES / script],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=env,
            text=True,
            cwd=root,
        )
        self.process.stdin.write(json.dumps(request) + "\n")
        self.process.stdin.flush()

    def wait(self, timeout=45):
        try:
            output, errors = self.process.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            self.kill()
            raise
        if self.process.returncode:
            import re

            trace = re.findall(r'File "([^"]+.py)", line (\d+)', errors)
            kind = errors.splitlines()[-1].partition(":")[0] if errors else "exit"
            kind = kind if re.fullmatch(r"[\w.]+", kind) else "failure"
            raise AssertionError((self.process.returncode, kind, [(Path(p).name, n) for p, n in trace[-5:]]))
        return json.loads(output.splitlines()[-1])

    def kill(self):
        if self.process.poll() is None:
            self.process.kill()
        self.process.communicate()


class Barrier:
    def __init__(self, directory):
        self.directory = Path(directory)

    def block(self):
        (self.directory / "entered").touch()
        deadline = time.monotonic() + 110
        while not (self.directory / "resume").exists():
            if time.monotonic() > deadline:
                raise TimeoutError("Receiver barrier expired")
            time.sleep(0.02)

    async def reached(self, actor):
        async with asyncio.timeout(15):
            while not (self.directory / "entered").exists():
                if actor.process.poll() is not None:
                    actor.wait()
                    raise AssertionError("Actor exited before the barrier")
                await asyncio.sleep(0.02)

    def release(self):
        (self.directory / "resume").touch()
