# packages/maxitor-plugin-sdk/src/maxitor_plugin_sdk/extensions/imports.py
"""Static review of importable Python sources. Trusted in-process code still needs human review."""

import ast
import sys
from importlib.util import resolve_name
from zipfile import ZipFile

_API = "maxitor.core.extension_api"
_HOST = sys.stdlib_module_names | {
    "maxitor",
    "maxitor_plugin_sdk",
    "aoa",
    "yaml",
    "packaging",
    "jsonschema",
    "jsonschema_rs",
    "httpx",
    "fastapi",
    "uvicorn",
    "pydantic",
    "sitecustomize",
    "usercustomize",
}
_OPAQUE = (".pth", ".pyc", ".pyo", ".pyd", ".so", ".dll", ".dylib", ".exe", ".whl", ".zip", ".egg", ".pyz")
_DYNAMIC = {"__import__", "builtins.__import__", "importlib.import_module"}
_LOADERS = {
    "sys.modules",
    "__builtins__",
    "pkgutil.resolve_name",
    "importlib.util",
    "importlib.machinery",
    "importlib.__import__",
    "importlib.reload",
    "runpy",
    "zipimport",
    "imp",
    "ctypes",
    "marshal",
    "exec",
    "eval",
    "compile",
    "builtins.exec",
    "builtins.eval",
    "builtins.compile",
}


def _under(module: str, root: str) -> bool:
    return module == root or module.startswith(root + ".")


def _check(module: str) -> None:
    if _under(module, "maxitor") and not _under(module, _API):
        raise ValueError(f"forbidden import {module}, use {_API}")
    if any(_under(module, loader) for loader in _LOADERS):
        raise ValueError(f"unsupported loader {module}")


def _absolute(name: str, package: str) -> str:
    try:
        return resolve_name(name, package)
    except (ImportError, ValueError):
        raise ValueError("invalid relative import") from None


def _aliases(tree: ast.Module, package: str) -> dict[str, str]:
    """Check each name in a parent import separately, including unused and conditional imports."""
    aliases = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for item in node.names:
                _check(item.name)
                if item.asname:
                    aliases[item.asname] = item.name
        if isinstance(node, ast.ImportFrom):
            parent = _absolute("." * node.level + (node.module or ""), package)
            for item in node.names:
                if item.name == "*" and parent in {"importlib", "builtins"}:
                    raise ValueError(f"unsupported loader {parent}.*")
                module = f"{parent}.{item.name}"
                _check(module)
                aliases[item.asname or item.name] = module
    return aliases


def _reference(node: ast.expr, aliases: dict[str, str]) -> str:
    if isinstance(node, ast.Name):
        return aliases.get(node.id, node.id)
    if isinstance(node, ast.Attribute):
        return f"{_reference(node.value, aliases)}.{node.attr}"
    return ""


def _argument(call: ast.Call, position: int, name: str) -> ast.expr | None:
    if len(call.args) > position:
        return call.args[position]
    return next((arg.value for arg in call.keywords if arg.arg == name), None)


def _literal(node: ast.expr | None) -> str:
    if (
        isinstance(node, ast.Constant)
        and isinstance(node.value, str)
        and node.value.isascii()
        and node.value.isprintable()
    ):
        return node.value
    raise ValueError("unsupported loader with a nonliteral import")


def _dynamic(call: ast.Call, loader: str, package: str) -> None:
    name = _literal(_argument(call, 0, "name"))
    if any(keyword.arg is None for keyword in call.keywords):
        raise ValueError("unsupported loader arguments")
    if loader == "importlib.import_module" and name.startswith("."):
        base = _argument(call, 1, "package")
        if not isinstance(base, ast.Name) or base.id != "__package__":
            package = _literal(base)
        name = _absolute(name, package)
    elif loader != "importlib.import_module":
        level = _argument(call, 4, "level")
        if level and not (isinstance(level, ast.Constant) and level.value == 0):
            raise ValueError("unsupported relative loader")
    _check(name)


def _calls(tree: ast.Module, aliases: dict[str, str], package: str) -> None:
    direct = {node.func: node for node in ast.walk(tree) if isinstance(node, ast.Call)}
    for node in ast.walk(tree):
        if not isinstance(node, ast.Name | ast.Attribute):
            continue
        ref = _reference(node, aliases)
        if ref in _DYNAMIC:
            if node not in direct:
                raise ValueError(f"unsupported indirect loader {ref}")
            _dynamic(direct[node], ref, package)
        elif ref in _LOADERS or ref.endswith((".import_module", ".__import__")):
            raise ValueError(f"unsupported loader {ref}")
        elif ref in {"getattr", "builtins.getattr"} and node in direct:
            args = direct[node].args
            if args and _reference(args[0], aliases) in {"importlib", "builtins", "__builtins__"}:
                raise ValueError("unsupported reflective loader")


def _source(path: str, data: bytes) -> None:
    package = path.rpartition("/")[0].replace("/", ".")
    try:
        tree = ast.parse(data, filename=path)
        aliases = _aliases(tree, package)
        _calls(tree, aliases, package)
    except (SyntaxError, UnicodeError, RecursionError):
        raise ValueError(f"{path}: invalid Python source") from None
    except ValueError as error:
        raise ValueError(f"{path}: {error}") from None


def check_sources(archive: ZipFile) -> None:
    """Refuse relocated files, startup hooks, host collisions and code we cannot inspect."""
    for path in archive.namelist():
        lower = path.casefold()
        top = lower.split("/")[0]
        if top.endswith(".data") or lower.endswith(_OPAQUE):
            raise ValueError(f"{path}: unsupported loader or opaque payload")
        if top.removesuffix(".py") in _HOST:
            raise ValueError(f"{path}: shadows a host package or startup hook")
        if lower.endswith(".py"):
            _source(path, archive.read(path))
