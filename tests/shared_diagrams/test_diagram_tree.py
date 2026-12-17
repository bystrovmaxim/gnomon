"""The native navigation must expose exactly the viewer's sidebar and actual fixture reads."""

import gzip
import json
from pathlib import Path

import pytest
import yaml
from maxitor.core.plugins.tree_builder import check_version

ROOT = Path(__file__).resolve().parents[2]
DATA = json.loads(gzip.decompress((Path(__file__).parent / "resources/diagrams.json.gz").read_bytes()))


@pytest.mark.parametrize("example", ["a", "b"])
def test_installed_pages_match_both_sidebars(example):
    package = ROOT / "packages" / f"maxitor-plugin-diagram-{example}"
    tree = yaml.safe_load((package / f"src/maxitor_diagram_{example}/navigation.yaml").read_bytes())
    check_version("diagram_" + example, tree, [])
    root, = tree["nodes"]
    apps, domains = root["children"]
    assert root["opens"] == "enter" and apps["opens"] == domains["opens"] == "expand"
    assert [apps["title"], domains["title"]] == ["Applications", "Domains"]
    views = json.loads((package / "web/views.json").read_bytes())
    leaves = apps["children"] + [node for parent in domains["children"] for node in parent["children"]]
    assert len(leaves) == len(views) == 28
    assert {node["page"] for node in leaves} == views.keys()
    for version in "AB":
        reads = DATA["reads"][version]
        side = reads["sidebar"][""]
        assert [item["title"] for item in apps["children"]] == [row["label"] for row in side["level2_diagrams"]]
        for parent, domain in zip(domains["children"], side["level2_nodes"], strict=True):
            assert parent["title"] == domain["label"]
            expected = [row for row in side["level3_diagrams"] if row["parent_id"] == domain["id"]]
            for leaf, row in zip(parent["children"], expected, strict=True):
                scope = views[leaf["page"]]
                if scope["kind"] == "lifecycle_fsm":
                    assert scope["lifecycle_graph_node_id"] == row["id"] and row["id"] in reads["lifecycle"]
                    assert scope["host_entity_interchange_id"] == row["host_id"]
                elif scope["kind"] == "erd":
                    assert scope["qualifier"] == domain["id"]
                    assert "1:" + domain["id"] in reads["entities"]
                else:
                    assert scope["kind"] + "_domain" == row["type"]
                    assert scope["domain_qualifier"] == domain["id"]
                    if scope["kind"] == "use_case":
                        assert domain["id"] in reads["useCases"]
