# packages/maxitor/maxitor-core/maxitor/core/plugins/plugin_tokens.py
"""
PluginTokensController — the tokens the core issues for plugins, signed with its Ed25519 key (EdDSA), and the JWKS
by which a plugin checks them (constitution 1.7.0, rule 56).

::

    {"iss": "maxitor", "aud": "<the plugin's passport id>", "sub": "<account id> | plugin:<passport id>",
     "sid": "...", "org": "<organization code>", "roles": ["member", "administrator"] | ["service"],
     "iat": ..., "exp": iat + 60}

The private key is read once from the PEM file the environment names and never leaves this object: no ``repr``,
log or error shows it. A plugin holds only the public key, from the JWKS, so no plugin can issue a token.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import uuid
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Any

import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from maxitor.core.errors import SignInRefusedError
from maxitor_plugin_sdk.installation_authority import InstallationAuthority
from maxitor_plugin_sdk.references.reference_request import ReferenceRequest
from maxitor_plugin_sdk.references.verified_reference_scope import VerifiedReferenceScope
from maxitor_plugin_sdk.roles import CORE_ROLES

from aoa.action_machine.intents.meta import meta
from aoa.action_machine.resources import BaseController

if TYPE_CHECKING:
    from maxitor.core.plugins.actions.read_plugin_access_action import LiveAccessResult
    from maxitor.core.plugins.actions.resolve_plugin_connections_action import Selection

#: Connection key under which actions receive the controller.
PLUGIN_TOKENS_CONNECTION_KEY = "plugin_tokens"
#: Who issues every plugin token.
ISSUER = "maxitor"
#: How long a plugin token lives.
TOKEN_LIFETIME = timedelta(seconds=60)
#: The claims a plugin token must carry.
REQUIRED_CLAIMS = ["iss", "aud", "sub", "sid", "org", "roles", "iat", "exp"]


@dataclass(frozen=True)
class RemovalReviewFacts:
    """Stable facts shared by removal preview and confirmation. No counts of business rows or queue cursors."""

    account: str
    session: str
    tab: str
    revision: int
    membership: str
    organization: str
    installation: str
    passport: str
    name: str
    release: str
    state: str
    selection: str
    scope: tuple[tuple[str, str, str, bool], ...]
    consequences: str
    references: tuple[str, ...]
    deliveries: tuple[tuple[str, str, int, int], ...]


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


@meta(
    description="Signs the tokens the core issues for plugins with its Ed25519 key and publishes the key's public half"
)
class PluginTokensController(BaseController):
    """
    AI-CORE-BEGIN
    ROLE: Issue and read plugin tokens; answer the JWKS.
    CONTRACT: ``issue`` signs a 60-second token for one plugin; ``read`` answers the claims of a token this core
        signed, unexpired, or ``None``; ``jwks`` answers the public key with its thumbprint as ``kid``.
    INVARIANTS: The private key is never shown; only EdDSA is accepted on reading.
    AI-CORE-END
    """

    def __init__(self, private_key: Ed25519PrivateKey) -> None:
        self._private = private_key
        raw = private_key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
        self._x = _b64(raw)
        # RFC 7638: the thumbprint of the key's required members in lexicographic order, without spaces.
        canonical = json.dumps({"crv": "Ed25519", "kty": "OKP", "x": self._x}, separators=(",", ":"), sort_keys=True)
        self.kid = _b64(hashlib.sha256(canonical.encode("ascii")).digest())

    @classmethod
    def from_file(cls, path: Path) -> PluginTokensController:
        """The controller over the Ed25519 private key in a PEM file; raise ``ValueError`` for anything else."""
        key = serialization.load_pem_private_key(path.read_bytes(), password=None)
        if not isinstance(key, Ed25519PrivateKey):
            raise ValueError(f"{path} does not hold an Ed25519 private key")
        return cls(key)

    def __repr__(self) -> str:
        return f"PluginTokensController(kid={self.kid!r})"

    @classmethod
    def get_wrapper_class(cls) -> None:
        """No wrapper: a nested action uses the same key."""
        return None

    def review_proof(self, plan: list[Any]) -> str:
        """Confirm the exact review without storing a pending decision."""
        data = json.dumps(plan, sort_keys=True, separators=(",", ":")).encode()
        return hashlib.sha256(self._private.sign(b"journal-review/" + data)).hexdigest()

    def removal_proof(self, identity: str, facts: RemovalReviewFacts) -> str:
        """Sign one review under a distinct purpose with the existing controller key."""
        return self.change_proof(["remove", identity, asdict(facts)])

    def matches_removal_proof(self, current: str, consumed: str) -> bool:
        """Compare a freshly computed marketplace proof with the exact consumed review."""
        return bool(current and consumed.isascii() and hmac.compare_digest(current, consumed))

    def change_proof(self, plan: list[Any]) -> str:
        """Seal a tab's exact marketplace proposal separately from journal consent."""
        data = json.dumps(plan, sort_keys=True, separators=(",", ":")).encode()
        return hashlib.sha256(self._private.sign(b"plugin-change/" + data)).hexdigest()

    def issue(
        self,
        audience: str,
        subject: str,
        session_id: str | None,
        organization: str,
        roles: list[str],
        now: datetime,
        *,
        authority: InstallationAuthority | None = None,
        tab: str | None = None,
        tab_revision: int = 0,
        journal: dict[str, str] | None = None,
        binding: str | None = None,
        edges: str | None = None,
        source: str | None = None,
        scope: str | None = None,
        reference: VerifiedReferenceScope | None = None,
        expires: int | None = None,
    ) -> str:
        """A token for the plugin ``audience``: the person or service, the organization and the roles, for 60 s."""
        claims = {
            "purpose": "delegated" if source else "original" if binding else "host",
            **(authority.model_dump(mode="json") if authority else {}),
            **({"binding": binding, "edges": edges} if binding else {}),
            **({"source": source, "scope": scope} if source else {}),
            **({"reference": reference.model_dump(mode="json")} if reference else {}),
            **({"tab": tab, "tab_revision": tab_revision} if tab else {}),
            **({"journal": journal} if journal else {}),
            "iss": ISSUER,
            "aud": audience,
            "sub": subject,
            "sid": session_id or str(uuid.uuid4()),
            "org": organization,
            "roles": [name for name in roles if name in CORE_ROLES],
            "iat": int(now.timestamp()),
            "exp": min(expires or 2**63, int((now + TOKEN_LIFETIME).timestamp())),
        }
        return jwt.encode(claims, self._private, algorithm="EdDSA", headers={"kid": self.kid})

    def read(self, token: str) -> dict[str, Any] | None:
        """The claims of an unexpired token this core signed, for whichever plugin; ``None`` otherwise."""
        try:
            claims: dict[str, Any] = jwt.decode(
                token,
                self._private.public_key(),
                algorithms=["EdDSA"],
                issuer=ISSUER,
                options={"verify_aud": False, "require": REQUIRED_CLAIMS},
            )
        except jwt.InvalidTokenError:
            return None
        return claims

    def gateway_claims(self, token: str, organization: str, *, delegated: bool = False) -> dict[str, Any]:
        """Only explicitly scoped plugin credentials enter discovery and delegation."""

        claims = self.read(token)
        purpose = "delegated" if delegated else "original"
        if not claims or claims.get("purpose") != purpose or claims["org"] != organization or (
            not delegated and "reference" in claims
        ):
            raise SignInRefusedError("unauthorized")
        required = ("sid", "aud", "sub", "binding", "edges")
        if any(not isinstance(claims.get(key), str) or not claims[key] for key in required):
            raise SignInRefusedError("unauthorized")
        if {"journal", "receiver"} & claims.keys() or not isinstance(claims.get("roles"), list):
            raise SignInRefusedError("unauthorized")
        if (
            any(not isinstance(claims[k], int) or isinstance(claims[k], bool) for k in ("iat", "exp"))
            or not 0 < claims["exp"] - claims["iat"] <= 60
        ):
            raise SignInRefusedError("unauthorized")
        self.check_subject(claims, delegated)
        return claims

    @staticmethod
    def check_subject(claims: dict[str, Any], delegated: bool) -> None:
        """Bind the signed identity to the original audience for both user and service calls."""
        origin = claims.get("source") if delegated else claims["aud"]
        if not isinstance(origin, str) or not origin:
            raise SignInRefusedError("unauthorized")
        claims["roles"] = [role for role in claims["roles"] if role in ("service", "member", "administrator")]
        if claims["roles"] == ["service"]:
            if claims["sub"] != "plugin:" + origin:
                raise SignInRefusedError("unauthorized")
        elif claims["roles"] not in (["member"], ["member", "administrator"]) or claims["sub"].startswith(
            ("plugin:", "core:")
        ):
            raise SignInRefusedError("unauthorized")

    def repair_ticket(
        self, access: LiveAccessResult, owner: Selection, consumer: Selection,
        operation: uuid.UUID, generation: uuid.UUID, actor: uuid.UUID, attempt: uuid.UUID, reason: str, expires: int,
    ) -> str:
        """Bind the operator's review to the same selected releases at service exchange."""
        return self.review_proof([
            "protected-repair", access.organization, access.identity(owner)[3:], access.identity(consumer)[3:],
            str(operation), str(generation), str(actor), str(attempt), reason, expires,
        ])

    def issue_reference_read(
        self, *, access: LiveAccessResult, account: str, session: str, code: str, owner: Selection,
        consumer: Selection | None, body: bytes, purpose: str | None = None,
    ) -> str:
        """The core alone can request candidate identities or their visibility to a particular member."""
        recipient = consumer or owner
        purpose = purpose or ("sources" if consumer else "candidates")
        root = f"/p/{recipient.name}/api/{code}"
        request = ReferenceRequest.parse("POST", f"{root}/references/v1/{purpose}", body, root=root)
        organization = uuid.UUID(access.organization)
        if (
            request.inspection_pair(organization) != (
                uuid.UUID(owner.installation), uuid.UUID(consumer.installation) if consumer else None,
            )
            or not owner.period or access.by_id(owner.passport_id) != owner
        ):
            raise SignInRefusedError("unauthorized")
        if (
            (consumer and (not consumer.period or access.by_id(consumer.passport_id) != consumer))
            or "member" not in access.roles
        ):
            raise SignInRefusedError("unauthorized")
        binding = VerifiedReferenceScope(
            purpose=request.purpose, request_digest=request.digest, organization_id=organization,
            user_id=uuid.UUID(access.membership.partition("/")[0]), owner_period=owner.period,
            owner_organization_plugin_id=uuid.UUID(owner.installation), owner_release_id=uuid.UUID(owner.version_id),
            consumer_organization_plugin_id=uuid.UUID(consumer.installation) if consumer else None,
            consumer_release_id=uuid.UUID(consumer.version_id) if consumer else None,
            consumer_period=consumer.period if consumer else None,
        )
        issued = int(datetime.now(UTC).timestamp())
        claims = {
            "iss": ISSUER, "aud": recipient.passport_id, "sub": account, "sid": session, "org": code,
            "roles": list(access.roles), "iat": issued, "exp": issued + 60, "purpose": "reference-read",
            "binding": self.review_proof([access.identity(owner), access.identity(recipient)]),
            "reference": binding.model_dump(mode="json"),
            **access.authorities[recipient.installation].model_dump(mode="json"),
        }
        return jwt.encode(claims, self._private, algorithm="EdDSA", headers={"kid": self.kid})

    def jwks(self) -> dict[str, list[dict[str, str]]]:
        """The public key as a JSON Web Key Set."""
        return {"keys": [{"kty": "OKP", "crv": "Ed25519", "x": self._x, "kid": self.kid, "use": "sig", "alg": "EdDSA"}]}

    def issue_writer(self, subject: str, release: str, process: str, tag: str) -> str:
        """Sign an organization-independent writer credential for exactly one release."""
        issued = int(datetime.now(UTC).timestamp())
        claims = {
            "iss": ISSUER,
            "aud": "maxitor",
            "sub": subject,
            "roles": ["service"],
            "sid": str(uuid.uuid4()),
            "iat": issued,
            "exp": issued + 60,
            "release": release,
            "process": process,
            "credential_tag": tag,
        }
        return jwt.encode(claims, self._private, algorithm="EdDSA", headers={"kid": self.kid})

    def issue_delivery(
        self,
        *,
        recipient: str,
        release: str,
        organization: uuid.UUID,
        code: str,
        generation: str,
        receiver: str,
        grant: uuid.UUID | None = None,
        authority: InstallationAuthority | None = None,
    ) -> str:
        """Bind the one-minute service credential to one recipient and one organization."""
        issued = int(datetime.now(UTC).timestamp())
        claims = {
            "iss": ISSUER,
            "sub": "core:events",
            "roles": ["events"],
            "aud": recipient,
            "release": release,
            "org": code,
            "organization_id": str(organization),
            "generation": generation,
            "receiver": receiver,
            "iat": issued,
            "exp": issued + 60,
            "sid": str(uuid.uuid4()),
        }
        if authority is not None:
            if authority.organization_id != organization or str(authority.release) != release:
                raise ValueError("inconsistent delivery recipient")
            claims.update(authority.model_dump(mode="json"))
        if grant is not None:
            claims["grant"] = str(grant)
        return jwt.encode(claims, self._private, algorithm="EdDSA", headers={"kid": self.kid})

    def read_writer(self, token: str) -> dict[str, Any] | None:
        required = ["iss", "aud", "sub", "roles", "sid", "iat", "exp", "release", "process", "credential_tag"]
        try:
            claims: dict[str, Any] = jwt.decode(
                token,
                self._private.public_key(),
                algorithms=["EdDSA"],
                issuer=ISSUER,
                audience="maxitor",
                options={"strict_aud": True, "require": required},
            )
        except (jwt.InvalidTokenError, TypeError, ValueError):
            return None
        if set(claims) != set(required) or claims["roles"] != ["service"]:
            return None
        if not all(
            isinstance(claims[k], str) and claims[k] for k in ("sub", "sid", "release", "process", "credential_tag")
        ):
            return None
        if any(not isinstance(claims[k], int) or isinstance(claims[k], bool) for k in ("exp", "iat")):
            return None
        if not 0 < claims["exp"] - claims["iat"] <= 60:
            return None
        return claims
