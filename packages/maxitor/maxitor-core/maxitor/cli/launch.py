# packages/maxitor/maxitor-core/maxitor/cli/launch.py
"""Dispatch the installed maxitor command without loading optional dependencies up front."""

import sys


def main() -> None:
    """Keep existing web and plugin invocations in the web launcher."""
    if sys.argv[1:2] == ["setup"]:
        try:
            from maxitor.plugin_installer import setup  # pylint: disable=import-outside-toplevel
        except ModuleNotFoundError:
            print('maxitor setup needs its extra: pip install "maxitor[plugin-installer]"', file=sys.stderr)
            raise SystemExit(2) from None
        raise SystemExit(setup.main(sys.argv[2:]))
    if sys.argv[1:2] == ["extension"]:
        _extension(sys.argv[2:])
        return
    from maxitor.web import launch  # pylint: disable=import-outside-toplevel

    launch.main()


def _extension(args: list[str]) -> None:
    if args[:1] != ["check"]:
        print("usage: maxitor extension check WHEEL --core VERSION [--core-wheel PATH]", file=sys.stderr)
        raise SystemExit(2)
    try:
        from maxitor_plugin_sdk.extensions import check  # pylint: disable=import-outside-toplevel
    except ModuleNotFoundError as error:
        if error.name not in {"maxitor_plugin_sdk", "yaml", "packaging", "jsonschema"}:
            raise
        print('maxitor extension check needs its extra: pip install "maxitor[plugins]"', file=sys.stderr)
        raise SystemExit(2) from None
    raise SystemExit(check.main(args[1:]))
