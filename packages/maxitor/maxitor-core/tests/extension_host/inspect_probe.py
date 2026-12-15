"""Stand diagnostics run under the serving account, using only the extension login."""

import asyncio
import json
import os
import sys
from pathlib import Path

import asyncpg
from maxitor.core.extensions.settings_file import PASSWORD, read_settings


async def inspect():
    assert "MAXITOR_INSTALLER_DSN" not in os.environ
    mode, path, *other = sys.argv[1:]
    values = read_settings(Path(path))
    if mode == "settings":
        expected = json.load(sys.stdin)
        if other:
            assert read_settings(Path(other[0]))[PASSWORD] == values[PASSWORD]
        assert values == {**expected, PASSWORD: values[PASSWORD]}
        return True
    db = await asyncpg.connect(user="ext_probe", password=values[PASSWORD], host="127.0.0.1", database="maxitor")
    try:
        assert await db.fetchval("SELECT current_user") == "ext_probe"
        if mode == "isolation":
            for query in (
                "SELECT id FROM platform.account",
                "SELECT id FROM plugins.plugin",
                "SELECT id FROM ext_other.private",
                "SELECT id FROM plugin_data.private",
            ):
                try:
                    await db.fetch(query)
                except asyncpg.InsufficientPrivilegeError:
                    continue
                raise AssertionError("private schema was readable")
            return True
        rows = await db.fetch("""SELECT id::text, core_version, to_jsonb(o)->>'label'
                                 FROM observations o ORDER BY created_at, id""")
        return [list(row) for row in rows]
    finally:
        await db.close()


if __name__ == "__main__":
    print(json.dumps(asyncio.run(inspect())))
