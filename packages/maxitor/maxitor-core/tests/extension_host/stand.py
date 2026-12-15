"""Drive a private PostgreSQL 16 and two-account Python stand from the repository root."""

import argparse
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
if __name__ == "__main__":
    sys.path.insert(0, str(HERE.parent.parent))
    from tests.extension_host import build_dependent, build_host, build_probe
    from tests.extension_host.contracts import VERSION
else:
    from . import build_dependent, build_host, build_probe
    from .contracts import VERSION

ROOT = build_probe.ROOT

LABEL = "maxitor.extension.stand"
GROUPS = ("approvals", "refusals", "interruption", "compatibility")
MARKER = ".extension-stand.json"


def docker(*args, data=None, env=None):
    return subprocess.check_output(["docker", *map(str, args)], input=data, env=env).decode().strip()


def save(root, state):
    path = root / MARKER
    path.write_text(json.dumps(state))
    path.chmod(0o600)


def claim(root):
    if root.is_symlink() or not root.is_dir() or any(root.iterdir()) or root.stat().st_uid != os.getuid():
        raise ValueError("Expected an empty stand directory owned by this user")
    root.chmod(0o700)
    state = {"root": str(root.resolve()), "id": secrets.token_hex(12), "images": {}}
    save(root, state)
    return state


def owned(root):
    path = root / MARKER
    if root.is_symlink() or path.is_symlink() or not path.is_file() or root.stat().st_uid != os.getuid():
        raise ValueError("Not an extension stand")
    state = json.loads(path.read_text())
    if state["root"] != str(root.resolve()) or not re.fullmatch("[a-f0-9]{24}", state["id"]):
        raise ValueError("Foreign stand directory")
    return state


def resource(state, suffix):
    return f"probe-{state['id']}-{suffix}"


def verify(state, name, *, volume=False):
    kind = "volume" if volume else "container"
    field = ".Labels" if volume else ".Config.Labels"
    if docker(kind, "inspect", "-f", "{{index " + field + ' "' + LABEL + '"}}', name) != state["id"]:
        raise ValueError("Refusing a foreign stand resource")
    return name


def image(root, wheel):
    # Never include credentials, the checkout or a deployed generation in the build context.
    with TemporaryDirectory() as directory:
        context = Path(directory)
        shutil.copy(HERE / "Dockerfile", context)
        shutil.copy(root / "requirements.txt", context)
        shutil.copytree(root / "local", context / "wheels")
        shutil.copy(wheel, context / "wheels")
        return docker("build", "-q", context).splitlines()[-1]


def prepare(root, state):
    ordinary, main, approval = build_host.builds(root)
    build_host.export(root)
    build_host.install(root, main)
    build_probe.build(root)
    build_probe.build(root / "approval", approval=True)
    build_dependent.build(root)
    state["images"] = {"main": image(root, main), "approvals": image(root, approval)}
    save(root, state)
    temporary = docker("create", state["images"]["main"])
    try:
        docker("cp", f"{temporary}:/pins/.", root / "bundle")
    finally:
        docker("rm", "-v", temporary)
    dependencies = sorted(p for p in (root / "bundle").glob("*.whl") if p != main)
    for package in (main, ordinary, approval):
        fingerprint = build_host.manifest(package.parent, package, dependencies)
        if package != ordinary:
            build_probe.profiles(package.parent.parent, fingerprint, approval=package == approval)
    from tests.test_extension_admission import check_releases

    check_releases(root)
    print(f"{VERSION}, {len(dependencies)} dependency wheels, four probe releases and two plugin projects", flush=True)


def agent(state, group, *args):
    name = verify(state, resource(state, group))
    subprocess.run(
        ["docker", "exec", "-w", "/harness", name, "python", "-u", "-m", "extension_host.runner", *args], check=True
    )


def launch(state, group):
    name = resource(state, group)
    db = verify(state, name + "-db")
    volume = verify(state, name + "-data", volume=True)
    image_id = state["images"]["approvals" if group == "approvals" else "main"]
    docker(
        "run",
        "--init",
        "-d",
        "--name",
        name,
        "--label",
        LABEL + "=" + state["id"],
        "--network",
        f"container:{db}",
        "-v",
        f"{volume}:/stand",
        image_id,
    )
    docker("exec", name, "mkdir", "-p", "/harness/extension_host")
    docker("cp", f"{HERE}/.", f"{name}:/harness/extension_host")
    for file in ("test_extension_stand.py", "test_extension_admission.py"):
        docker("cp", HERE.parent / file, f"{name}:/harness/{file}")


def provision(root, state, group):
    name = resource(state, group)
    label = LABEL + "=" + state["id"]
    passwords = {who: secrets.token_urlsafe(36) for who in ("core", "installer", "postgres", "session")}
    docker("volume", "create", "--label", label, name + "-data")
    verify(state, name + "-data", volume=True)
    docker(
        "run",
        "-d",
        "--name",
        name + "-db",
        "--label",
        label,
        "-p",
        "127.0.0.1::8765",
        "-e",
        "POSTGRES_DB=maxitor",
        "-e",
        "POSTGRES_PASSWORD",
        "postgres:16",
        env={**os.environ, "POSTGRES_PASSWORD": passwords["postgres"]},
    )
    launch(state, group)
    for _ in range(120):
        if docker("exec", name + "-db", "sh", "-c", "pg_isready -h 127.0.0.1 -U postgres -d maxitor || true").endswith(
            "accepting connections"
        ):
            break
        time.sleep(0.25)
    else:
        raise TimeoutError("PostgreSQL did not become ready")
    sql = (ROOT / "packages/maxitor/maxitor-core/maxitor/core/bootstrap.sql").read_bytes()
    prefix = f"\\set core_password {passwords['core']}\n\\set installer_password {passwords['installer']}\n"
    docker(
        "exec",
        "-i",
        name + "-db",
        "psql",
        "-U",
        "postgres",
        "-d",
        "maxitor",
        "-v",
        "ON_ERROR_STOP=1",
        "-q",
        "-f",
        "-",
        data=prefix.encode() + sql,
    )
    docker("exec", "-i", name, "sh", "-c", "umask 077 && cat > /stand/credentials", data=json.dumps(passwords).encode())
    source = root / "approval" if group == "approvals" else root
    for path in [source / folder for folder in ("bundle", "private", "wheels")] + list(source.glob("*.yaml")):
        docker("cp", path, f"{name}:/stand/")
    if group == "refusals":
        docker("cp", root / "ordinary", f"{name}:/stand/")
    if group == "interruption":
        docker("cp", next((root / "ordinary").glob("maxitor-*.whl")), f"{name}:/stand/ordinary.whl")
    if group == "compatibility":
        for folder in ("plugins", "dependent", "mixed", "notes", "targets"):
            docker("cp", root / folder, f"{name}:/stand/")
    agent(state, group, "init")
    if group == "main":
        agent(state, group, "clean")
        print("Core URL http://" + docker("port", name + "-db", "8765/tcp"), flush=True)
        print("Installed reviewer", root / "host/bin/maxitor")
        print("Ordinary target", next((root / "ordinary").glob("maxitor-*.whl")))


@contextmanager
def disposable(root, state, group):
    name = resource(state, group)
    try:
        provision(root, state, group)
        yield
    finally:
        for instance in (name, name + "-db"):
            if docker(
                "ps", "-aq", "--filter", "name=^/" + instance + "$", "--filter", "label=" + LABEL + "=" + state["id"]
            ):
                docker("rm", "-fv", verify(state, instance))
        volume = name + "-data"
        if docker(
            "volume", "ls", "-q", "--filter", "name=^" + volume + "$", "--filter", "label=" + LABEL + "=" + state["id"]
        ):
            docker("volume", "rm", verify(state, volume, volume=True))


def snapshot(root, name):
    """Expose the non-secret lock for comparison. The two users and runtime stay in the container."""
    target = docker("exec", name, "readlink", "/stand/deployment/current")
    if not re.fullmatch(r"releases/[a-f0-9]{32}/extensions", target):
        raise ValueError("Invalid stand selection")
    folder = root / "deployment" / target
    folder.mkdir(parents=True, exist_ok=True)
    docker("cp", f"{name}:/stand/deployment/{target}/extensions.lock", folder)
    current = root / "deployment/current"
    new = current.with_name(".next")
    new.symlink_to(target)
    new.replace(current)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "operation", choices=("prepare", "run", "start", "observe", "restart", "rebuild", "cases", "stop")
    )
    parser.add_argument("--root", required=True, type=Path)
    parser.add_argument("--group", choices=GROUPS)
    args, command = parser.parse_known_args()
    root, op = args.root.absolute(), args.operation
    if command and op != "run":
        parser.error("only run accepts additional arguments")
    if op == "prepare":
        state = claim(root)
        prepare(root, state)
        provision(root, state, "main")
        return
    state = owned(root)
    if op == "cases":
        if not args.group:
            parser.error("cases requires --group")
        with disposable(root, state, args.group):
            agent(state, args.group, args.group)
        return
    name = verify(state, resource(state, "main"))
    if op == "run":
        if command[:4] in (["--", "maxitor", "plugin", "check"], ["--", "maxitor", "extension", "check"]):
            raise SystemExit(subprocess.call([root / "host/bin/maxitor", *command[2:]]))
        if command[:4] != ["--", "maxitor", "setup", "--profile"] or len(command) != 5:
            parser.error("expected -- maxitor setup --profile <stand profile>")
        profile = Path(command[4]).absolute()
        if profile.parent != root or profile.is_symlink() or profile.suffix != ".yaml":
            parser.error("expected a stand profile")
        # Copy the operator inputs again so a changed or missing wheel is checked at setup.
        for folder in ("wheels", "bundle", "private"):
            source = root / folder
            if not source.is_dir() or source.is_symlink():
                raise ValueError(f"Expected stand folder {folder}")
            docker("exec", name, "rm", "-rf", f"/stand/{folder}")
            docker("cp", source, f"{name}:/stand/")
        docker("exec", name, "chown", "-R", "installer:stand", "/stand/private")
        docker("cp", profile, f"{name}:/stand/")
        agent(state, "main", "setup", profile.name)
        snapshot(root, name)
    elif op == "stop":
        if docker("inspect", "-f", "{{.State.Running}}", name) == "true":
            agent(state, "main", "drain")
        docker("stop", name, verify(state, name + "-db"))
    elif op == "rebuild":
        agent(state, "main", "drain")
        docker("exec", name, "mv", "/stand/bundle", "/stand/.offline")
        docker("rm", "-f", name)
        launch(state, "main")
        try:
            agent(state, "main", "start")
        finally:
            docker("exec", name, "mv", "/stand/.offline", "/stand/bundle")
    else:
        agent(state, "main", op)


if __name__ == "__main__":
    main()
