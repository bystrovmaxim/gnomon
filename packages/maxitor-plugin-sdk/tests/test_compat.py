# packages/maxitor-plugin-sdk/tests/test_compat.py
"""Each refusal of the compatibility decision names every side; a set that fits passes."""

from __future__ import annotations

from dataclasses import replace
from itertools import permutations

import pytest
from maxitor_plugin_sdk.compat import Change, CorePassport, Dependency, PluginPassport, decide, decide_change
from maxitor_plugin_sdk.extensions.release import Release as ExtensionRelease
from maxitor_plugin_sdk.extensions.requirement import Requirement as ExtensionRequirement

CORE = CorePassport(version="4.0.0", reads={"plugin-passport": [1], "navigation": [1], "foreign-keys": [1]}, sdk=1)


def plugin(
    plugin_id: str = "io.github.acme.tags",
    version: str = "2.1.0",
    *,
    needs: tuple[Dependency, ...] = (),
    maxitor: str = ">=4.0,<5",
    sdk: int | None = 1,
    navigation: int = 1,
) -> PluginPassport:
    return PluginPassport(
        id=plugin_id,
        version=version,
        maxitor=maxitor,
        sdk=sdk,
        formats={"plugin-passport": 1, "navigation": navigation},
        dependencies=needs,
    )


TAGS = plugin()
PEOPLE = plugin("io.github.acme.people", "1.4.0")
NOTES = plugin("io.github.acme.notes", "0.3.0", needs=(Dependency("io.github.acme.tags", ">=2.0,<3"),))


def test_a_set_that_fits_passes() -> None:
    assert decide(CORE, [TAGS, PEOPLE, NOTES]) == []


def test_a_format_the_core_does_not_read() -> None:
    [refusal] = decide(CORE, [plugin(navigation=2)])
    assert refusal.kind == "format"
    assert refusal.sides == ("io.github.acme.tags 2.1.0", "maxitor 4.0.0")
    assert "navigation in format 2" in refusal.message and "reads navigation in format 1" in refusal.message


def test_a_core_outside_the_plugin_range() -> None:
    [refusal] = decide(CORE, [plugin(maxitor=">=5.0,<6")])
    assert refusal.kind == "core_range"
    assert refusal.message == "io.github.acme.tags 2.1.0 needs maxitor >=5.0,<6; this core is maxitor 4.0.0"


def test_two_versions_of_one_plugin() -> None:
    [refusal] = decide(CORE, [TAGS, plugin(version="2.2.0")])
    assert refusal.kind == "two_versions"
    assert refusal.sides == ("io.github.acme.tags 2.1.0", "io.github.acme.tags 2.2.0")


def test_installing_a_second_version_beside_the_first() -> None:
    [refusal] = decide_change(CORE, [TAGS], Change("install", plugin(version="2.2.0")))
    assert refusal.kind == "two_versions" and "upgrade it instead" in refusal.message


def test_a_cycle() -> None:
    a = plugin("io.github.acme.a", "1.0.0", needs=(Dependency("io.github.acme.b", ">=1,<2"),))
    b = plugin("io.github.acme.b", "1.0.0", needs=(Dependency("io.github.acme.a", ">=1,<2"),))
    [refusal] = decide(CORE, [a, b])
    assert refusal.kind == "cycle"
    assert refusal.sides == ("io.github.acme.a", "io.github.acme.b")
    assert refusal.message.endswith("io.github.acme.a → io.github.acme.b → io.github.acme.a")


def test_a_foreign_sdk_major() -> None:
    [refusal] = decide(CORE, [plugin(sdk=2)])
    assert refusal.kind == "sdk_major"
    assert refusal.message == "io.github.acme.tags 2.1.0 is built with SDK 2; maxitor 4.0.0 is built with SDK 1"


def test_a_plugin_that_names_no_sdk_major() -> None:
    [refusal] = decide(CORE, [plugin(sdk=None)])
    assert refusal.kind == "sdk_major" and "no SDK major" in refusal.message


def test_a_missing_dependency() -> None:
    [refusal] = decide(CORE, [NOTES])
    assert refusal.kind == "dependency"
    assert refusal.sides == ("io.github.acme.notes 0.3.0", "io.github.acme.tags")


def test_an_upgrade_that_breaks_a_dependent() -> None:
    [refusal] = decide_change(CORE, [TAGS, NOTES], Change("upgrade", plugin(version="3.0.0")))
    assert refusal.kind == "dependency"
    assert refusal.sides == (
        "io.github.acme.notes 0.3.0",
        "io.github.acme.tags 3.0.0",
        "upgrading io.github.acme.tags 2.1.0 to 3.0.0",
    )
    assert refusal.message.startswith(
        "upgrading io.github.acme.tags 2.1.0 to 3.0.0 breaks a dependent: io.github.acme.notes 0.3.0 needs io.github.acme.tags >=2.0,<3"
    )


def test_a_removal_that_breaks_a_dependent() -> None:
    [refusal] = decide_change(CORE, [TAGS, NOTES], Change("remove", removed="io.github.acme.tags"))
    assert refusal.kind == "dependency"
    assert refusal.sides[-1] == "removing io.github.acme.tags 2.1.0"
    assert (
        "io.github.acme.notes 0.3.0 needs io.github.acme.tags >=2.0,<3, and io.github.acme.tags is not installed"
        in refusal.message
    )


def test_an_upgrade_and_a_removal_nobody_depends_on_pass() -> None:
    assert decide_change(CORE, [TAGS, PEOPLE, NOTES], Change("upgrade", plugin(version="2.9.0"))) == []
    assert decide_change(CORE, [TAGS, PEOPLE, NOTES], Change("remove", removed="io.github.acme.people")) == []


def test_a_core_upgrade_is_decided_against_every_plugin() -> None:
    newer = CorePassport(version="5.0.0", reads=CORE.reads, sdk=1)
    refusals = decide(newer, [TAGS, PEOPLE])
    assert [r.kind for r in refusals] == ["core_range", "core_range"]

PROBE = ExtensionRequirement("probe", ">=1.0,<2")
AUX = ExtensionRequirement("probe_aux", ">=2.0,<3")


@pytest.mark.parametrize(
    ("requirements", "inventory", "kind", "unmet", "actual"),
    [
        ((PROBE,), {}, "extension_missing", PROBE, None),
        ((PROBE,), {"probe": "1.0.0"}, None, None, None),
        ((PROBE,), {"probe": "1.1.0"}, None, None, None),
        ((PROBE,), {"probe": "2.0.0"}, "extension_range", PROBE, "2.0.0"),
        ((PROBE, AUX), {"probe": "1.1.0", "probe_aux": "2.1.0"}, None, None, None),
        ((PROBE, AUX), {"probe": "1.1.0"}, "extension_missing", AUX, None),
        ((PROBE, AUX), {"probe": "2.0.0", "probe_aux": "2.1.0"}, "extension_range", PROBE, "2.0.0"),
    ],
)
def test_two_inventories_are_independent(requirements, inventory, kind, unmet, actual):
    target = CorePassport("4.22.0", {"plugin-passport": [4]}, 1)
    dependent = PluginPassport.of(
        dict(
            id=TAGS.id,
            version=TAGS.version,
            passport=4,
            sdk=1,
            requires={"maxitor": ">=4"},
            dependencies=[dict(extension=r.extension, version=r.versions) for r in requirements],
        )
    )
    assert dependent.dependencies == () and dependent.extension_requirements == requirements

    def releases():
        return (ExtensionRelease(k, v) for k, v in inventory.items())

    refusals = decide(target, iter([dependent]), extensions=releases())
    assert decide_change(target, iter([]), Change("install", dependent), extensions=releases()) == refusals
    if kind is None:
        assert refusals == []
    else:
        (refusal,) = refusals
        assert (refusal.kind, refusal.extension, refusal.required, refusal.actual) == (
            kind,
            unmet.extension,
            unmet.versions,
            actual,
        )
        assert dependent.label in refusal.sides and unmet.extension in refusal.sides
        assert f"{unmet.extension} {unmet.versions}" in refusal.message and (actual or "missing") in refusal.message


def test_extension_core_and_duplicates():
    item = ExtensionRelease("probe", "1.2.0", ">=5")
    (refusal,) = decide(CORE, [], extensions=[item])
    assert refusal.kind == "core_range" and "probe" in refusal.message and ">=5" in refusal.message
    with pytest.raises(ValueError, match="probe"):
        decide(CORE, [], extensions=[item, item])
    with pytest.raises(ValueError, match="probe"):
        decide_change(CORE, [], Change("install", TAGS), extensions=iter([item, item]))


def test_only_plugin_edges_make_cycles_and_names_do_not_alias():
    same = plugin("probe")
    mixed = replace(TAGS, dependencies=(Dependency("probe", ">=1"),), extension_requirements=(PROBE,))
    release = ExtensionRelease("probe", "1.0.0")
    assert [r.kind for r in decide(CORE, [same, mixed])] == ["extension_missing"]
    assert [r.kind for r in decide(CORE, [mixed], extensions=[release])] == ["dependency"]
    assert not decide(CORE, [same, mixed], extensions=[release])
    loop = replace(same, dependencies=(Dependency(TAGS.id, ">=1"),))
    assert [r.kind for r in decide(CORE, [mixed, loop], extensions=[release])] == ["cycle"]
    legacy = PluginPassport("notes", "1.0", ">=4", 1, {"plugin-passport": 3}, ())
    assert not decide_change(CorePassport("4.22",{"plugin-passport":[3]},1),[], Change("install",legacy))


def test_versioned_sdk_and_file_matrix():
    target = CorePassport("4.25.0", {"plugin-passport": [3, 4, 5, 6]}, 2, (1, 2))
    for number in (3, 4, 5, 6):
        for major in (1, 2, 3):
            build = replace(plugin(sdk=major), formats={"plugin-passport": number})
            problems = [item.kind for item in decide(target, [build])]
            assert problems == ([] if major == 2 or (major == 1 and number < 5) else ["sdk_major"])
    assert [item.kind for item in decide(replace(target, reads={"plugin-passport": [3, 4]}),
                                            [replace(build, sdk=2)])] == ["format"]
    assert [item.kind for item in decide(target, [replace(build, sdk=2, maxitor=">=5")])] == ["core_range"]


CURRENT = CorePassport("4.25.0", {"plugin-passport": [3, 4, 5, 6]}, 2, (1, 2))


def release(identity, name, *edges):
    return PluginPassport.of({
        "passport": 6, "sdk": 2, "requires": {"maxitor": ">=4,<5"}, "version": "1.0.0",
        "id": identity, "name": name, "dependencies": edges,
    })


def optional(identity, name):
    return {"id": identity, "name": name, "optional": True, "version": ">=1,<2"}


@pytest.mark.parametrize("consumer,provider,short", [
    ("org.team.digest", "org.team.inventory", "catalog"),
    ("net.app.board", "net.data.directory", "contacts"),
])
def test_format6_install_order_and_removal(consumer, provider, short):
    left = release(consumer, "summary", optional(provider, short))
    right = release(provider, short)
    assert left.dependencies[0].name == right.name == short and left.dependencies[0].optional
    for a, b in permutations((left, right)):
        assert decide_change(CURRENT, [], Change("install", a)) == []
        assert decide_change(CURRENT, [a], Change("install", b)) == []
    assert decide_change(CURRENT, [left, right], Change("remove", removed=provider)) == []
    assert decide_change(CURRENT, [left, right], Change("upgrade", replace(right, version="2.0.0"))) == []
    older = CorePassport("4.24.0", {"plugin-passport": [3, 4, 5]}, 2, (1, 2))
    assert [r.kind for r in decide(older, [left])] == ["format"]


@pytest.mark.parametrize("flags", [{}, {"optional": False}])
def test_format6_required_provider_and_resolved_names(flags):
    edge = {"id": "org.b", "version": ">=1,<2", "source": {"pip": "books"}, **flags}
    a = release("org.a", "viewer", edge, optional("org.c", "library"))
    b = release("org.b", "shelf")
    assert [r.kind for r in decide(CURRENT, [a])] == ["dependency"]
    assert [r.kind for r in decide(CURRENT, [a, replace(b, version="2.1.0")])] == ["dependency"]
    assert decide(CURRENT, [a, b]) == []
    [conflict] = decide(CURRENT, [a, replace(b, name="library")])
    assert conflict.kind == "dependency" and "library" in conflict.message


def test_format6_only_matching_optional_edges_close_cycles():
    a = release("org.a", "summary", optional("org.b", "catalog"))
    b = release("org.b", "catalog", optional("org.a", "summary"))
    for other in (replace(b, name="other"), replace(b, id="net.b"), replace(b, version="2.0.0")):
        assert decide(CURRENT, [a, other]) == []
    c = release("org.c", "archive", optional("org.a", "summary"))
    mixed = replace(b, dependencies=(Dependency(c.id, ">=1"),))
    incompatible = replace(c, version="0.9.0")
    assert [r.kind for r in decide(CURRENT, [a, mixed, incompatible])] == ["dependency"]
    for group, path in [((a, b), "org.a → org.b → org.a"), ((a, mixed, c), "org.a → org.b → org.c → org.a")]:
        for order in permutations(group):
            [refusal] = decide(CURRENT, order)
            assert refusal.kind == "cycle" and refusal.message.endswith(path)
