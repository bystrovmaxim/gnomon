# packages/maxitor-plugin-sdk/tests/test_extension_imports.py
"""Every importable member is reviewed, even when the entry point never refers to it."""

import pytest
from maxitor_plugin_sdk.extensions.wheel import review

from .extension_wheels import PACKAGE, extension


@pytest.mark.parametrize(
    "statement",
    [
        "import maxitor.core.extension_api",
        "from maxitor.core import extension_api as api",
        "from maxitor.core.extension_api.contracts import Context as C",
        "import maxitor.core.extension_api.sockets as public",
        "import maxitor_plugin_sdk.compat",
        "from . import local",
        "from .sub import Thing",
        "from .. import helper",
        "import importlib as lib; lib.import_module('maxitor.core.extension_api')",
        "from importlib import import_module as load; load('.extension_api', 'maxitor.core')",
        "from importlib import import_module; import_module('.local', __package__)",
        "__import__('maxitor.core.extension_api.sockets')",
        "# import maxitor.core.private\nlabel = 'maxitor.core.storage'",
    ],
)
def test_public_and_local_imports(statement: str) -> None:
    review(extension(changes={PACKAGE + "sub/unused.py": statement.encode()}))


@pytest.mark.parametrize(
    ("statement", "reason"),
    [
        ("import maxitor.core.storage as hidden", "maxitor.core.storage"),
        ("import os, maxitor.core.storage", "maxitor.core.storage"),
        ("import maxitor", "maxitor"),
        ("from maxitor import core as c", "maxitor.core"),
        ("from maxitor.core import extension_api, plugins as p", "maxitor.core.plugins"),
        ("from maxitor.core import *", "maxitor.core"),
        ("from maxitor.web import launch", "maxitor.web"),
        ("from maxitor.core.extension_api_internal import X", "extension_api_internal"),
        ("if False:\n    import maxitor.core.private", "maxitor.core.private"),
        ("from ..maxitor.core import private", "relative"),
        ("__import__('maxitor.core.storage')", "maxitor.core.storage"),
        ("import builtins as b; b.__import__('maxitor.core.plugins')", "maxitor.core.plugins"),
        ("from builtins import __import__ as load; load('maxitor.cli')", "maxitor.cli"),
        ("import importlib as lib; lib.import_module('maxitor.core.plugins')", "maxitor.core.plugins"),
        (
            "from importlib import import_module as read; read('.plugins', package='maxitor.core')",
            "maxitor.core.plugins",
        ),
        (
            "from importlib import import_module; import_module('maxitor.core.extension_api_extra')",
            "extension_api_extra",
        ),
        ("import importlib; loader = importlib.import_module; loader(name)", "loader"),
        ("import importlib; importlib.import_module(name)", "loader"),
        ("__import__('maxitor.' + target)", "loader"),
        ("from importlib.util import spec_from_file_location as spec; spec('x', path)", "loader"),
        ("from importlib.machinery import SourceFileLoader", "loader"),
        ("import importlib; getattr(importlib, 'import_module')(name)", "loader"),
        ("import runpy; runpy.run_path(path)", "loader"),
        ("import importlib; alias = importlib; alias.import_module('maxitor.core.storage')", "loader"),
        ("__import__('importlib').import_module(module)", "loader"),
        ("import sys; sys.modules['maxitor.core.storage']", "loader"),
        ("__builtins__['__import__'](name)", "loader"),
        ("import importlib; importlib.import_module('.secret', 'maxitor.core')", "maxitor.core.secret"),
        ("import pkgutil; pkgutil.resolve_name('maxitor.core.storage')", "loader"),
        ("exec(text)", "loader"),
        ("this is : invalid", "source"),
    ],
)
def test_forbidden_or_unresolved_imports(statement: str, reason: str) -> None:
    path = PACKAGE + "unused.py"
    with pytest.raises(ValueError) as refused:
        review(extension(changes={path: statement.encode()}))
    assert path in str(refused.value) and reason in str(refused.value)


@pytest.mark.parametrize(
    "path",
    [
        "maxitor/core/extension_api.py",
        "maxitor.py",
        "maxitor_plugin_sdk/__init__.py",
        "aoa/action_machine/x.py",
        "yaml.py",
        "json/__init__.py",
        "sitecustomize.py",
        "usercustomize/__init__.py",
        "startup.pth",
        "pkg.data/purelib/maxitor/__init__.py",
        "pkg.data/scripts/maxitor",
        "maxitor_probe/private.pyc",
        "maxitor_probe/lib.so",
        "maxitor_probe/native.pyd",
        "maxitor_probe/ext.dll",
        "maxitor_probe/other.zip",
        "maxitor_probe/payload.whl",
        "maxitor_probe/embedded.pyz",
    ],
)
def test_shadow_startup_and_opaque_code(path: str) -> None:
    with pytest.raises(ValueError) as refused:
        review(extension(changes={path: b"opaque"}))
    assert path in str(refused.value)
