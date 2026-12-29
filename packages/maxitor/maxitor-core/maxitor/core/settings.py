# packages/maxitor/maxitor-core/maxitor/core/settings.py
"""
CoreSettings — the core's process settings, read once from the environment.

Every secret here comes from the environment and is never written to a log, an error or a ``repr``.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from uuid import UUID

from maxitor.core.extensions.selection import Selection
from maxitor.core.plugins.event_process import writer_settings
from maxitor_plugin_sdk.events.writer_settings import WriterSettings

#: The ways in that are providers, in the order the page shows them.
PROVIDERS = ("google", "github", "facebook", "yandex", "mailru")
#: The ways in that work in Russia.
RUSSIAN_WAYS = frozenset({"email", "yandex", "mailru"})


@dataclass(frozen=True)
class ProviderKeys:
    """One provider's app: its client id and secret."""

    client_id: str
    client_secret: str = field(repr=False)


@dataclass(frozen=True)
class CoreSettings:
    """
    AI-CORE-BEGIN
    ROLE: What the core's process is configured with.
    CONTRACT: ``from_environment`` reads every MAXITOR_* variable the core uses; ``session_secret`` and
        ``gateway_key_file`` (the Ed25519 private key that signs plugin tokens) are required.
    INVARIANTS: Secrets are never in the ``repr``.
    AI-CORE-END
    """

    session_secret: str = field(repr=False)
    public_url: str = "http://localhost:3000"
    policy_version: int = 1
    #: How many days an invitation waits to be accepted before it expires.
    invitation_days: int = 14
    dsn: str | None = field(default=None, repr=False)
    mail_from: str = "Maxitor <no-reply@maxitor.aoa.run>"
    mail_outbox: Path | None = None
    postbox_key_id: str | None = None
    postbox_secret: str | None = field(default=None, repr=False)
    geoip_database: Path | None = None
    wheel_store: Path = Path(".core-stand/wheels")
    wheel_max_bytes: int = 50 * 1024 * 1024
    gateway_key_file: Path | None = None
    providers: dict[str, ProviderKeys] = field(default_factory=dict, repr=False)

    presence_connections: int = 2048
    selection: Selection | None = None
    writer: WriterSettings | None = None
    event_operators: frozenset[str] = frozenset()
    removal_socket: Path | None = None

    @staticmethod
    def operator_accounts(raw: str) -> frozenset[str]:
        if not raw.strip():
            return frozenset()
        items = raw.split(",")
        try:
            accounts = frozenset(str(UUID(item.strip())) for item in items)
            if len(accounts) != len(items):
                raise ValueError
        except ValueError:
            raise ValueError("invalid MAXITOR_EVENTS_OPERATOR_ACCOUNTS") from None
        return accounts

    @classmethod
    def from_environment(cls, *, selection: Selection | None = None) -> CoreSettings:
        """The settings the environment gives."""
        env = os.environ
        if selection is None and "MAXITOR_EXTENSIONS_DIR" in env:
            selection = Selection.pin(Path(env["MAXITOR_EXTENSIONS_DIR"]))
        key_id, secret = env.get("MAXITOR_POSTBOX_KEY_ID"), env.get("MAXITOR_POSTBOX_SECRET")
        key_file = env.get("MAXITOR_POSTBOX_KEY_FILE")
        if key_file and not (key_id and secret):
            data = json.loads(Path(key_file).read_text(encoding="utf-8"))
            key_id, secret = data["access_key"]["key_id"], data["secret"]
        providers = {}
        for name in PROVIDERS:
            client_id = env.get(f"MAXITOR_{name.upper()}_CLIENT_ID")
            client_secret = env.get(f"MAXITOR_{name.upper()}_CLIENT_SECRET")
            if client_id and client_secret:
                providers[name] = ProviderKeys(client_id, client_secret)
        return cls(
            session_secret=env["MAXITOR_SESSION_SECRET"],
            selection=selection,
            writer=writer_settings(selection, "web"),
            event_operators=cls.operator_accounts(env.get("MAXITOR_EVENTS_OPERATOR_ACCOUNTS", "")),
            presence_connections=int(env.get("MAXITOR_PRESENCE_CONNECTIONS", "2048")),
            public_url=env.get("MAXITOR_PUBLIC_URL", "http://localhost:3000").rstrip("/"),
            policy_version=int(env.get("MAXITOR_POLICY_VERSION", "1")),
            invitation_days=int(env.get("MAXITOR_INVITATION_DAYS", "14")),
            dsn=env.get("MAXITOR_CORE_DSN"),
            mail_from=env.get("MAXITOR_MAIL_FROM", "Maxitor <no-reply@maxitor.aoa.run>"),
            mail_outbox=Path(env["MAXITOR_MAIL_OUTBOX"]) if env.get("MAXITOR_MAIL_OUTBOX") else None,
            postbox_key_id=key_id,
            postbox_secret=secret,
            geoip_database=Path(env["MAXITOR_GEOIP_DATABASE"]) if env.get("MAXITOR_GEOIP_DATABASE") else None,
            removal_socket=Path(env["MAXITOR_REMOVAL_SOCKET"]) if env.get("MAXITOR_REMOVAL_SOCKET") else None,
            wheel_store=Path(env.get("MAXITOR_WHEEL_STORE", ".core-stand/wheels")),
            wheel_max_bytes=int(env.get("MAXITOR_WHEEL_MAX_BYTES", str(50 * 1024 * 1024))),
            gateway_key_file=Path(env["MAXITOR_GATEWAY_KEY_FILE"]),
            providers=providers,
        )

    def redirect_uri(self, provider: str) -> str:
        """The address a provider sends the person back to."""
        return f"{self.public_url}/api/v1/sign-in/{provider}/callback"
