"""Real marketplace checks, signed organization HTTP requests and one worker action at a time."""

import asyncio
from datetime import UTC, datetime
from uuid import UUID

import httpx
import yaml
from maxitor.core.plugins.actions.check_version_action import CheckParams, CheckVersionAction
from maxitor.core.plugins.actions.deploy_and_install_action import DeployAndInstallAction, DeployParams
from maxitor.core.tokens import SESSION_COOKIE, SessionTokensController
from maxitor.plugin_installer.loop import run_action
from maxitor.plugin_installer.process import add_wheel, connections_of
from maxitor.plugin_installer.settings import InstallerSettings
from test_extension_admission import MATRIX, QUEUE

from aoa.action_machine.graph.node_graph_coordinator_factory import create_node_graph_coordinator
from aoa.action_machine.resources.postgres import PostgresPool
from aoa.action_machine.runtime.action_product_machine import ActionProductMachine

from . import runner as r
from .build_dependent import NOTES_ID, PLUGIN
from .scenarios import UPDATE, changed, checkpoint, restore
from .system import sql

MIXED = "org.example.mixed"
MAJOR = "probe-2.0.yaml"
URL = "http://127.0.0.1:8765/api/v1"


def uid(number):
    return str(UUID(int=number))


def offline(project, *contains, code=1, version=r.VERSION, extension=None, wheel=None):
    args = ["maxitor", "plugin", "check", r.ROOT / project, "--core", version]
    if extension:
        args.extend(["--extension", "probe=" + extension])
    if wheel:
        args.extend(["--core-wheel", r.ROOT / f"targets/maxitor-{wheel}-py3-none-any.whl"])
    output = r.command(args, code=code, contains=contains)
    print("author", project, version, extension, code, output[:180])


def author_checks():
    before = r.state()
    path = r.ROOT / "dependent/src/dependent/maxitor-plugin.yaml"
    for fault in ("duplicate", "source"):
        data = yaml.safe_load(path.read_bytes())
        edges = data["dependencies"]
        if fault == "duplicate":
            edges.append(dict(edges[0]))
        else:
            edges[0]["source"] = {"pip": "stand-dependent"}
        with changed(path, yaml.safe_dump(data).encode()):
            offline("dependent", "maxitor-plugin.yaml", extension="1.1.0")
    offline("targets/notes", "fits", code=0)
    offline("targets/notes", "navigation in format 4", "reads navigation in format 3", version="4.7.0", wheel="4.7.0")
    offline(
        "dependent",
        "plugin-passport in format 4",
        "reads plugin-passport in format 3",
        version="4.21.1",
        wheel="4.21.1",
        extension="1.1.0",
    )
    offline("targets/notes", "4.7.0", r.VERSION, "--core-wheel", code=2, version="4.7.0")
    offline("targets/notes", "requested maxitor 4.7.0, found 4.21.1", version="4.7.0", wheel="4.21.1")
    offline("mixed", "dependency:", NOTES_ID, extension="1.1.0")
    assert r.state() == before
    print("Two requirements: see the recorded T057, T058 and T060 matrix. No probe_aux deployment.")


def seed():
    r.change(f"""BEGIN;
        INSERT INTO platform.account(id,name,email,policy_version,policy_accepted_at,policy_accepted_ip,created_at)
            VALUES ('{uid(1)}','Alex','test@example.test',1,now(),'127.0.0.1',now());
        INSERT INTO organization.organization(id,name,code,created_by,created_at,who_may_invite) VALUES
            ('{uid(2)}','One','one','{uid(1)}',now(),'administrators'),
            ('{uid(3)}','Two','two','{uid(1)}',now(),'administrators');
        INSERT INTO organization."user"(organization_id,id,account_id,name,is_admin,status,created_at) VALUES
            ('{uid(2)}','{uid(4)}','{uid(1)}','Alex',true,'active',now()),
            ('{uid(3)}','{uid(5)}','{uid(1)}','Alex',true,'active',now());
        COMMIT;""")


async def worker(action, params, settings):
    machine = ActionProductMachine(graph_coordinator=create_node_graph_coordinator())
    async with PostgresPool(settings.dsn, min_size=1, max_size=2) as pool:
        return await run_action(machine, connections_of(settings, pool), action, params)


def installer():
    return InstallerSettings(
        dsn=r.dsn("installer"), extensions_dir=r.LINK, wheel_store=r.ROOT / "store", runtime=r.ROOT / "runtime"
    )


async def marketplace(pattern):
    settings = installer()
    (path,) = (r.ROOT / "plugins").glob(pattern + "-*.whl")
    version = await add_wheel(path, settings)
    result = await worker(CheckVersionAction(), CheckParams(version_id=version), settings)
    assert result.state == "active", (pattern, result.state)
    # The admission boundary consumes an existing build. No Docker socket is mounted in the runner.
    await sql(
        """INSERT INTO plugins.plugin_build(id,plugin_version_id,core_version,state,image,started_at,finished_at)
                VALUES (gen_random_uuid(),$1,$2,'built','stand-only',now(),now())""",
        version,
        r.VERSION,
        execute=True,
    )


def request(expected, *, plugin=PLUGIN, code="two", operation="install"):
    before = r.state()
    token = SessionTokensController(r.credentials()["session"]).session(uid(1), datetime.now(UTC))
    headers = {"Origin": "http://localhost:3000", "Cookie": f"{SESSION_COOKIE}={token}"}
    with httpx.Client(headers=headers, trust_env=False, timeout=12) as client:
        binding = client.post(URL + "/presence/bind", json={"code": code})
        assert binding.status_code == 200, binding.status_code
        result = client.post(
            URL + "/plugins/" + operation,
            json={"code": code, "passport_id": plugin},
            headers={"x-maxitor-tab": binding.json()["binding"], "x-maxitor-tab-revision": "0"},
        )
    answer = result.json()
    assert (r.selected(), r.inventory()) == before[:2]
    if expected in ("installing", "disabled"):
        assert result.status_code == 200 and answer["state"] == expected, (result.status_code, answer)
    else:
        assert result.status_code == 409 and answer["error"] == expected, (result.status_code, answer)
        assert r.state() == before
        if expected.startswith("extension_"):
            assert answer["extension"] == "probe" and answer["range"] == ">=1.0,<2"
    print("HTTP", result.status_code, operation, plugin, code, expected, answer.get("detail", ""))
    return answer


def finish(expect, *, plugin=PLUGIN):
    before = r.state()
    (row,) = r.rows(
        """SELECT o.id::text, o.plugin_version_id::text FROM plugins.organization_plugin o
                     JOIN plugins.plugin p ON p.id=o.plugin_id WHERE o.organization_id=$1 AND p.passport_id=$2
                     AND o.state='installing'""",
        uid(3),
        plugin,
    )
    params = DeployParams(organization_id=uid(3), row_id=row[0], version_id=row[1])
    result = asyncio.run(worker(DeployAndInstallAction(), params, installer()))
    assert (r.selected(), r.inventory()) == before[:2]
    (status,) = r.rows("SELECT state, reason FROM plugins.organization_plugin WHERE id=$1", row[0])
    assert result.state == status[0] == expect, status
    print("installer", plugin, *status)
    if expect == "failed":
        assert all(word in status[1] for word in ("extension_range", "probe >=1.0,<2", "2.0.0"))
        assert not r.value("SELECT EXISTS(SELECT 1 FROM pg_roles WHERE rolname='plg_dependent_1_0_0')")
        assert not r.value("SELECT EXISTS(SELECT 1 FROM pg_namespace WHERE nspname='dependent_1_0_0')")
        assert not (r.ROOT / "runtime/dependent_1_0_0/plugin.env").exists()
    return status[1]


def upgrade(name):
    before = r.state()
    r.setup(name)
    assert r.state()[1:] == before[1:]
    assert r.selected() != before[0]


def matrix():
    for number, decision in MATRIX.items():
        restore()
        seed()
        if number:
            r.setup(f"probe-{number[:-2]}.yaml")
        r.start()
        asyncio.run(marketplace("stand_dependent"))
        if decision == "installing":
            offline("dependent", "fits", extension=number, code=0)
        else:
            offline("dependent", decision, ">=1.0,<2", extension=number)
        request(decision)
        if number is None:
            asyncio.run(marketplace("maxitor_plugin_template"))
            request("installing", plugin=NOTES_ID)
            finish("enabled", plugin=NOTES_ID)
        elif decision == "installing":
            finish("enabled")
        r.drain()


def queue():
    restore()
    seed()
    r.setup(UPDATE)
    r.start()
    asyncio.run(marketplace("stand_dependent"))
    baseline = checkpoint()
    history = r.ledger()
    first = r.observations()[0]
    queued_installs(baseline, history, first, QUEUE)


def queued_installs(baseline, history, first, orders):
    for number, activate_first, outcome in orders:
        restore(baseline)
        r.start()
        request("installing")
        upgrade(f"probe-{number[:-2]}.yaml")
        assert r.plugins()[0][2] == "installing"
        if activate_first:
            r.restart()
            assert r.plugins()[0][2] == "installing"
        if number == "2.0.0" and not activate_first:
            assert request("extension_range", code="one")["inventory"] == "selected"
        reason = finish(outcome)
        if outcome == "failed":
            assert ("active" if activate_first else "selected") in reason
            request("extension_range", operation="retry")
        if not activate_first:
            r.restart()
        assert r.inventory()[0][1] == number and r.plugins()[0][2] == outcome
        assert r.observations()[0] == first and r.ledger() == history
    restore(baseline)
    r.start()
    request("installing")
    finish("enabled")
    for status in ("enabled", "disabled"):
        if status == "disabled":
            request("disabled", operation="disable")
        assert r.plugins()[0][2] == status
        answer = r.setup(MAJOR, reason=f"organization {uid(3)}, {PLUGIN} 1.0.0 requires probe >=1.0,<2")
        assert "proposed 2.0.0" in answer
        r.observe()
    restore(baseline)
    r.start()
    asyncio.run(marketplace("maxitor_plugin_template"))
    asyncio.run(marketplace("stand_mixed"))
    request("missing_dependency", plugin=MIXED)
    request("installing", plugin=NOTES_ID)
    finish("enabled", plugin=NOTES_ID)
    request("installing", plugin=MIXED)
    finish("enabled", plugin=MIXED)
    r.drain()


def run():
    author_checks()
    matrix()
    queue()
