"""Independent example releases for the gateway and frame tests."""

from datetime import timedelta
from uuid import uuid4

from tests.fakes import World

ORG = "atlas"
BASE = "/api/v1/gateway/"


def pair(reverse=False):
    w = World()
    w.signed(w.sign_up())
    for code in ("atlas", "other"):
        assert w.client.post("/api/v1/organizations", json={"name": code, "code": code}).is_success
    p = w.plugins
    root = dict(
        parent="root", node_order=1, title="List", icon=None, page="/", each_source=None, each_key=None, roles=[]
    )
    catalog = p.offer(
        "org.catalog",
        "catalog",
        "Catalog",
        deployed=True,
        nodes=(
            dict(root, full_name="catalog:home"),
            dict(
                root,
                full_name="catalog:items",
                parent="catalog:home",
                each_source="items",
                each_key="item_id",
                page=None,
            ),
        ),
    )
    board = p.offer(
        "org.board",
        "board",
        "Board",
        deployed=True,
        nodes=(
            dict(root, full_name="board:home"),
            dict(root, full_name="board:summary", parent="catalog:items", page="/summary/{item_id}", opens="enter"),
            dict(
                root,
                full_name="board:detail",
                parent="board:summary",
                page="/detail/{item_id}",
                roles=["administrator"],
            ),
            dict(root, full_name="board:other", parent="catalog:unknown", page="/extra"),
        ),
    )
    p.tables["plugin_optional_dependencies"].append(
        dict(plugin_version_id=board, passport_id="org.catalog", provider_name="catalog", version_range=">=1,<2")
    )
    for release in (catalog, board):
        for kind in ("backend", "frontend"):
            p.tables["plugin_process"].append(dict(version_id=release, kind=kind, address="http://127.0.0.1:4100"))
    for index, org in enumerate(w.storage.tables["organization"]):
        for release in (board, catalog) if bool(index) ^ reverse else (catalog, board):
            p.tables["organization_plugin"].append(
                dict(
                    id=str(uuid4()),
                    organization_id=org["id"],
                    plugin_id=p._version_of(release)["plugin_id"],
                    plugin_version_id=release,
                    state="enabled",
                    reason=None,
                    installed_by=next(u["id"] for u in w.storage.tables['"user"'] if u["organization_id"] == org["id"]),
                    created_at=p.clock,
                    updated_at=None,
                )
            )
    return w


def selected(w, name, code=ORG):
    org = next(o for o in w.storage.tables["organization"] if o["code"] == code)
    plugin = w.plugins._plugin_by("name", name)
    return next(
        r
        for r in w.plugins.tables["organization_plugin"]
        if r["organization_id"] == org["id"] and r["plugin_id"] == plugin["id"]
    )


def issued(w, name="board", **params):
    answer = w.client.post(BASE + "pass", json=dict(organization=ORG, plugin=name, kind="backend", **params))
    assert answer.is_success, answer.text
    return answer.json()["token"]


def exchange(w, token, **changes):
    data = dict(
        organization=ORG,
        plugin="catalog",
        kind="backend",
        method="GET",
        scope="/p/catalog/api/atlas/items?id=7",
        token=token,
    )
    return w.client.post(BASE + "exchange", json={**data, **changes})


def replay(w, token, **changes):
    data = dict(
        organization=ORG,
        release=selected(w, "catalog")["plugin_version_id"],
        plugin="catalog",
        method="GET",
        scope="/p/catalog/api/atlas/items?id=7",
    )
    return w.client.post(
        BASE + "delegation/check", headers={"Authorization": "Bearer " + token}, json={**data, **changes}
    )


def advance(row):
    row["updated_at"] = (row.get("updated_at") or row["created_at"]) + timedelta(microseconds=1)
