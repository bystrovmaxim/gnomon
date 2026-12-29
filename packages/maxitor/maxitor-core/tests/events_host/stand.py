"""Run the event exercises from a checkout, with a new private root per installation."""

import argparse
import importlib
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
if __name__ == "__main__":
    sys.path.insert(0, str(HERE.parent.parent))
    from tests.events_host import build, installation
else:
    from . import build, installation

GROUPS = ("admission", "examples", "journal", "operations", "failures", "optional", "references", "removal")


def run(args):
    root = args.root.absolute()
    installation.local_only()
    if args.action == "prepare":
        state = installation.claim(root)
        try:
            image = build.prepare(root, state)
            installation.provision(root, state, image)
        except BaseException:
            installation.cleanup(state)
            raise
        return
    state = installation.owned(root)
    if args.action == "stop":
        installation.cleanup({**state, "id": state["id"] + "-example"})
        installation.cleanup(state)
        (root / "private-example.json").unlink(missing_ok=True)
        return
    if args.action == "run":
        if args.command != ["maxitor", "setup", "--profile", str(root / "events.yaml")]:
            raise ValueError("Only the prepared events profile can be installed")
        print(installation.agent(state, "setup"))
    elif args.action == "start":
        installation.agent(state, "start", background=True)
        for _ in range(120):
            if installation.agent(state, "status") == "ready":
                print("Core http://" + installation.address(state, 8765))
                return
            time.sleep(0.25)
        raise TimeoutError("Activation or worker failed")
    else:
        if installation.agent(state, "status") != "ready":
            raise ValueError("Start the installation first")
        group = args.group if args.action == "check" else "examples"
        installation.bind_fixtures(
            root, optional=group in ("optional", "removal"), references=group in ("references", "removal"),
        )
        if args.action == "measure":
            capacity = importlib.import_module("tests.events_host.capacity")
            capacity.measure(root, state, args.output)
            return
        module = importlib.import_module("tests.events_host." + group)
        if args.action == "example":
            report = module.example(root, state, args)
        else:
            report = module.check(root, state)
            (root / (group + ".json")).write_text(json.dumps(report, indent=2))
        print(installation.safe(json.dumps(report), {}))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    for action in ("prepare", "run", "start", "check", "example", "measure", "stop"):
        command = commands.add_parser(action)
        command.add_argument("--root", type=Path, required=True)
        if action == "check":
            command.add_argument("--group", choices=GROUPS, required=True)
        elif action == "measure":
            command.add_argument("--output", type=Path, required=True)
        elif action == "run":
            command.add_argument("command", nargs="*")
        elif action == "example":
            command.add_argument("--organization", choices=("atlas",), required=True)
            selection = command.add_mutually_exclusive_group(required=True)
            selection.add_argument("--accept-invitation", action="store_true")
            selection.add_argument("--add")
            selection.add_argument("--rename-last")
            selection.add_argument("--close-task", action="store_true")
    run(parser.parse_args())


if __name__ == "__main__":
    main()
