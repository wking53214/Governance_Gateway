"""Optional adapter: check an Authority grant as a SIGNET signature.

The gateway core ships no verifier and no key handling. This module turns a
SIGNET ``verify(data, signature) -> bool`` callable into the gateway's
``artifact_grant_verifier(Authority, signing_digest) -> bool``. It imports nothing
from SIGNET, so the package stays stdlib only. The caller builds the SIGNET
verifier (``signet.verify.verifier(registry, purpose)``) and hands it in.

What a grant means here. ``Authority.actor`` names who is acting and
``Authority.grant`` is ``<key_id>:<128 lowercase hex characters>``, the SIGNET
envelope with its 64 signature bytes written as hex. The signature is over
LABEL plus a canonical JSON object holding the actor and the artifact's
``signing_digest()``. That digest covers every field except the grant, because
the integrity digest covers the grant and a grant cannot sign something that
contains itself. One grant covers one actor on one artifact and cannot be moved.

What it does not do. It checks no expiry (R3), action (R6), scope (R7) or
replay (R8). Revocation is whatever the SIGNET registry does with a revoked
key. Accepting an artifact is still not authorization to act on it.
"""

from __future__ import annotations

import json
import re
from typing import Callable

from .models import Authority

#: The label a SIGNET purpose must register so it accepts these bytes.
LABEL = b"governance-gateway-authority/1\n"

_GRANT = re.compile(r"([A-Za-z0-9._-]{1,64}):([0-9a-f]{128})")
_DIGEST = re.compile(r"[0-9a-f]{64}")


def signed_bytes(actor: str, digest: str, label: bytes = LABEL) -> bytes:
    """The exact bytes a grant signs: the label, then canonical JSON."""
    body = json.dumps(
        {"actor": actor, "digest": digest},
        sort_keys=True, separators=(",", ":"), ensure_ascii=True,
    )
    return label + body.encode("ascii")


def encode_grant(key_id: str, signature_bytes: bytes) -> str:
    """Write a SIGNET signature (64 raw bytes) as a grant string."""
    if len(signature_bytes) != 64:
        raise ValueError("a signature is 64 bytes")
    return f"{key_id}:{signature_bytes.hex()}"


def signet_authority_verifier(
    verify: Callable[[bytes, bytes], bool], *, label: bytes = LABEL
) -> Callable[[Authority, str], bool]:
    """Build an ``artifact_grant_verifier`` from a SIGNET verify callable.

    Fails closed: a malformed grant or digest is False, and so is anything but
    a literal True from ``verify``.
    """
    if not callable(verify):
        raise TypeError("verify must be a callable (data, signature) -> bool")

    def check(authority: Authority, digest: str) -> bool:
        if not isinstance(authority, Authority) or not isinstance(digest, str):
            return False
        if not _DIGEST.fullmatch(digest):
            return False
        match = _GRANT.fullmatch(authority.grant)
        if match is None:
            return False
        key_id, hex_signature = match.groups()
        signature = key_id.encode("ascii") + b":" + bytes.fromhex(hex_signature)
        return verify(signed_bytes(authority.actor, digest, label), signature) is True

    return check
