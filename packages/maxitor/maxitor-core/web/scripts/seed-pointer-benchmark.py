"""Create synthetic sign-ins and versioned rows in an empty loopback benchmark database."""

import asyncio
import json
import os
import secrets
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlparse
from uuid import uuid4

from maxitor.core.passwords import hash_password
from maxitor.core.storage.core_storage import CoreStorage

from aoa.action_machine.resources.postgres import PostgresPool


async def main():
    dsn = os.environ["MAXITOR_CORE_DSN"]
    address = urlparse(dsn)
    if address.hostname != "127.0.0.1" or address.port != 55777:
        raise ValueError("Use the dedicated local pointer benchmark database on port 55777")
    output = Path(os.environ["MAXITOR_LOAD_ACCOUNTS"])
    if output.exists():
        raise ValueError("The credential file already exists")
    password = secrets.token_urlsafe(32)
    password_hash = hash_password(password)
    accounts = []
    async with PostgresPool(dsn, min_size=1, max_size=2) as pool:
        store = CoreStorage(pool=pool)
        await store.open()
        try:
            if await store.code_taken("pointer-load"):
                raise ValueError("The fixture already exists")

            async def seed():
                at = datetime.now(UTC)
                org = str(uuid4())
                for i in range(1001):
                    user, account = str(uuid4()), str(uuid4())
                    name, email = f"Load {i:04d}", f"pointer-{i:04d}@example.test"
                    await store.insert(
                        "account",
                        {
                            "id": account,
                            "name": name,
                            "email": email,
                            "policy_version": 1,
                            "policy_accepted_at": at,
                            "policy_accepted_ip": "127.0.0.1",
                            "created_at": at,
                        },
                        at,
                        account,
                        "LoadFixture",
                    )
                    if i == 0:
                        await store.insert(
                            "organization",
                            {
                                "id": org,
                                "name": "Pointer load",
                                "code": "pointer-load",
                                "who_may_invite": "any_user",
                                "created_by": account,
                                "created_at": at,
                            },
                            at,
                            account,
                            "LoadFixture",
                        )
                    await store.insert(
                        "sign_in",
                        {
                            "id": str(uuid4()),
                            "account_id": account,
                            "provider": "email",
                            "provider_subject": email,
                            "email": email,
                            "password_hash": password_hash,
                            "password_changed_at": at,
                            "added_ip": "127.0.0.1",
                            "added_at": at,
                        },
                        at,
                        account,
                        "LoadFixture",
                    )
                    await store.insert(
                        '"user"',
                        {
                            "organization_id": org,
                            "id": user,
                            "account_id": account,
                            "name": name,
                            "is_admin": True,
                            "status": "active",
                            "created_at": at,
                        },
                        at,
                        account,
                        "LoadFixture",
                    )
                    accounts.append({"email": email, "password": password, "person": user})

            await store.in_transaction(seed)
        finally:
            await store.close()
    with os.fdopen(os.open(output, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "w") as out:
        json.dump(accounts, out)


if __name__ == "__main__":
    asyncio.run(main())
