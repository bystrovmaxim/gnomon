# packages/maxitor/maxitor-core/tests/fakes.py
"""
The core's backend in tests: storage in memory, a country chosen by the test, letters kept in a list, providers
that answer what the test says, and a logger that keeps every line and its event.
"""

from __future__ import annotations

import json
import tempfile
from pathlib import Path
from typing import Any, cast

import httpx
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fastapi.testclient import TestClient
from maxitor.core.gateways.geoip import GeoIpGateway
from maxitor.core.gateways.letters import Letter
from maxitor.core.gateways.mail import MailGateway
from maxitor.core.gateways.providers import GATEWAYS, ProviderPerson, ProviderRefusedError
from maxitor.core.presence.registry import PRESENCE_CONNECTION_KEY, PresenceRegistryController
from maxitor.core.server import create_app
from maxitor.core.settings import CoreSettings
from maxitor.core.tokens import SESSION_COOKIE

from aoa.action_machine.graph.node_graph_coordinator_factory import create_node_graph_coordinator
from aoa.action_machine.intents.meta import meta
from aoa.action_machine.logging.base_logger import BaseLogger
from aoa.action_machine.logging.log_coordinator import LogCoordinator
from aoa.action_machine.runtime.action_product_machine import ActionProductMachine
from tests.fake_storage import MemoryCoreStorage

SECRET = "a-test-secret-that-is-long-enough-for-hs256"


@meta(description="A country chosen by the test")
class ChosenCountryGateway(GeoIpGateway):
    """Answers the country the test sets; ``None`` means unknown."""

    def __init__(self) -> None:
        super().__init__(None)
        self.country: str | None = None

    async def country_of(self, ip: str | None) -> str | None:
        return self.country


@meta(description="Letters kept in a list, for tests")
class KeptMailGateway(MailGateway):
    """Keeps every letter; ``fail`` makes the next send fail."""

    def __init__(self) -> None:
        super().__init__("Maxitor <no-reply@maxitor.aoa.run>")
        self.letters: list[Letter] = []
        self.fail = False

    async def _send(self, letter: Letter) -> None:
        from maxitor.core.gateways.mail import MailNotDeliveredError  # pylint: disable=import-outside-toplevel

        if self.fail:
            raise MailNotDeliveredError("Postbox answered 500")
        self.letters.append(letter)

    def last_code(self) -> str:
        subject = self.letters[-1].subject
        return subject.split(" — ")[0].replace(" ", "")


async def _answered_person(self: Any, code: str, verifier: str) -> ProviderPerson:
    """The provider's person is what the test put in ``person_answer``; the code ``refused`` is refused."""
    _ = verifier
    if code == "refused" or self.person_answer is None:
        raise ProviderRefusedError("refused")
    return cast(ProviderPerson, self.person_answer)


#: One answering class per provider: the graph keeps each class by its own name.
ANSWERING: dict[str, type] = {
    name: meta(description=f"{name} as the test answers")(
        type(
            f"Answering{base.__name__}",
            (base,),
            {
                "__module__": __name__,
                "__qualname__": f"Answering{base.__name__}",
                "person_answer": None,
                "person": _answered_person,
            },
        )
    )
    for name, base in GATEWAYS.items()
}


def provider_double(name: str) -> Any:
    """A provider gateway whose person the test sets."""
    return ANSWERING[name]("client-id", "client-secret", f"http://localhost:3000/api/v1/sign-in/{name}/callback")


class KeptLogger(BaseLogger):
    """Keeps every line: its message and its event."""

    def __init__(self) -> None:
        super().__init__()
        self.lines: list[tuple[str, Any]] = []

    async def write(self, scope: Any, message: str, var: Any, ctx: Any, state: Any, params: Any, indent: int) -> None:
        self.lines.append((message, var))

    def events(self) -> list[str]:
        return [type(var).__name__ for _m, var in self.lines]


class World:
    """The backend with its doubles."""

    def __init__(self, wheel_max_bytes: int = 50 * 1024 * 1024) -> None:
        self.storage = MemoryCoreStorage()
        self.presence = PresenceRegistryController()
        self.geo = ChosenCountryGateway()
        self.mail = KeptMailGateway()
        self.providers = {name: provider_double(name) for name in GATEWAYS}
        self.logger = KeptLogger()
        machine = ActionProductMachine(
            graph_coordinator=create_node_graph_coordinator(), log_coordinator=LogCoordinator(loggers=[self.logger])
        )
        from tests.plugin_fakes import MemoryPluginsStorage  # pylint: disable=import-outside-toplevel

        self.plugins = MemoryPluginsStorage(self.storage)
        self.wheels = Path(tempfile.mkdtemp(prefix="wheels-"))
        self.gateway_key = Ed25519PrivateKey.generate()
        key_file = Path(tempfile.mkdtemp(prefix="gateway-")) / "gateway-key.pem"
        key_file.write_bytes(
            self.gateway_key.private_bytes(
                serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
            )
        )
        from maxitor.core.extensions.event_intake import EventIntakeController

        self.intake = EventIntakeController({})
        app = create_app(
            CoreSettings(
                session_secret=SECRET,
                wheel_store=self.wheels,
                wheel_max_bytes=wheel_max_bytes,
                gateway_key_file=key_file,
            ),
            resources={
                "event_intake": self.intake,
                "core": self.storage,
                "plugins": self.plugins,
                "plugin_registry": self.plugins,
                "geoip": self.geo,
                "mail": self.mail,
                PRESENCE_CONNECTION_KEY: self.presence,
                **self.providers,
            },
            machine=machine,
        )
        self.client = TestClient(app)
        self.client.event_hooks["request"].append(self._bind_organization_write)

    def _bind_organization_write(self, request: httpx.Request) -> None:
        """Existing API fixtures represent independent signed-in tabs. A supplied context is used verbatim."""
        path = request.url.path
        if request.method != "POST" or "x-maxitor-tab" in request.headers or not path.startswith((
            "/api/v1/organizations/", "/api/v1/plugins/",
        )):
            return
        code = json.loads(request.content or b"{}").get("code")
        if code and request.headers.get("cookie"):
            reply = self.client.post("/api/v1/presence/bind", json={"code": code},
                                     headers={"Origin": "http://localhost:3000", "cookie":request.headers["cookie"]})
            if reply.is_success:
                request.headers["x-maxitor-tab"] = reply.json()["binding"]
                request.headers["x-maxitor-tab-revision"] = "0"

    def signed(self, token: str) -> None:
        self.client.cookies.set(SESSION_COOKIE, token)

    def sign_up(self, email: str = "anna@example.com", password: str = "CorrectHorse!42", name: str = "Anna") -> str:
        """Create an account by email and answer its session token."""
        assert self.client.post("/api/v1/sign-up", json={"email": email, "password": password}).status_code == 200
        consent = self.client.post(
            "/api/v1/sign-up/confirm", json={"email": email, "code": self.mail.last_code()}
        ).json()["consent_token"]
        return str(
            self.client.post("/api/v1/account", json={"consent_token": consent, "name": name, "accepted": True}).json()[
                "session_token"
            ]
        )
