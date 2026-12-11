"""Minimal validation boundary for Governance Gateway V0.1."""

from __future__ import annotations

from enum import Enum
import logging
from typing import Any, Callable
import re

from .dashboard import GateDashboard
from .models import Artifact, Authority, EpistemicStatus, GateReason, GateResult, Scope, _digest_fields


_HEX64 = re.compile(r"^[0-9a-f]{64}$")


class GatewayProfile(str, Enum):
    """How strictly the gateway treats authority.

    DEVELOPMENT (the default) keeps the original behaviour: the integrity
    digest is unkeyed, so with no verifier set (``authority_verifier``,
    ``artifact_authority_verifier`` or ``artifact_grant_verifier``) any
    well-formed ``Authority`` passes, including one on an edited and re-sealed
    artifact.

    PRODUCTION refuses to build a gateway without at least one caller-supplied
    callable verifier (``authority_verifier``, ``artifact_authority_verifier``
    or ``artifact_grant_verifier``).
    The package ships no default verifier and no key, and a production gateway
    whose verifiers are all later removed refuses every artifact with
    ``MISSING_AUTHORITY``.
    """

    DEVELOPMENT = "development"
    PRODUCTION = "production"


class GovernanceGateway:
    """Validate governed artifacts without transforming them."""

    def __init__(
        self,
        dashboard: GateDashboard | None = None,
        authority_verifier: Callable[[Authority], bool] | None = None,
        *,
        profile: GatewayProfile | str = GatewayProfile.DEVELOPMENT,
        artifact_authority_verifier: Callable[[Authority, str], bool] | None = None,
        artifact_grant_verifier: Callable[[Authority, str], bool] | None = None,
    ) -> None:
        try:
            resolved = GatewayProfile(profile)
        except ValueError:
            raise ValueError(f"unknown gateway profile: {profile!r}") from None
        if resolved is GatewayProfile.PRODUCTION and not (
            callable(authority_verifier) or callable(artifact_authority_verifier)
            or callable(artifact_grant_verifier)
        ):
            raise ValueError(
                "the production profile requires an explicit callable authority_verifier,"
                " artifact_authority_verifier or artifact_grant_verifier; there is no default"
            )
        for name, value in (
            ("authority_verifier", authority_verifier),
            ("artifact_authority_verifier", artifact_authority_verifier),
            ("artifact_grant_verifier", artifact_grant_verifier),
        ):
            if resolved is GatewayProfile.PRODUCTION and value is not None and not callable(value):
                raise ValueError(f"{name} must be callable in the production profile")
        self._profile = resolved
        #: Optional outcome counter. Records only; never changes a decision.
        self.dashboard = dashboard
        #: Optional check that an Authority is genuinely held (registered, not
        #: expired). None keeps the original behaviour: in the development
        #: profile with no other verifier set, any Authority passes.
        #: When set: literal True accepts; literal False refuses with
        #: MISSING_AUTHORITY; any other return value, or an exception, refuses
        #: with AUTHORITY_VERIFIER_UNAVAILABLE (a malformed response or outage is
        #: not proof the grant is invalid). The verifier receives only the Authority.
        self.authority_verifier = authority_verifier
        #: Optional artifact-aware check, called as ``f(authority, digest)`` where
        #: ``digest`` is the artifact's verified integrity digest, so a verifier can
        #: bind an authority to exactly this artifact. Same answer semantics as
        #: ``authority_verifier``. If both are set, both must accept.
        self.artifact_authority_verifier = artifact_authority_verifier
        #: Optional check for a grant that is a signature. Called as
        #: ``f(authority, digest)`` where ``digest`` is ``Artifact.signing_digest()``:
        #: every field except the grant, so the grant can sign it. Same answer
        #: semantics as the other verifiers; if several are set, all must accept.
        self.artifact_grant_verifier = artifact_grant_verifier

    @property
    def profile(self) -> GatewayProfile:
        """The profile fixed at construction. Read-only."""
        return self._profile

    def evaluate(self, artifact: Any) -> GateResult:
        """Decide accept or reject, then record the outcome if a dashboard is attached."""
        result = self._judge(artifact)
        if self.dashboard is not None:
            # Counting is observability only. A failing dashboard is logged and
            # must never change the verdict or raise into the caller.
            try:
                self.dashboard.record(result)
            except Exception:
                logging.getLogger(__name__).exception("dashboard failed to record a decision")
        return result

    def _judge(self, artifact: Any) -> GateResult:
        if not isinstance(artifact, Artifact):
            return GateResult.reject(GateReason.INVALID_ARTIFACT)

        try:
            if not isinstance(artifact.artifact_id, str) or not artifact.artifact_id.strip():
                return GateResult.reject(GateReason.INVALID_ARTIFACT)

            if not isinstance(artifact.provenance, dict) and not hasattr(artifact.provenance, "items"):
                return GateResult.reject(GateReason.MISSING_PROVENANCE)
            if not artifact.provenance:
                return GateResult.reject(GateReason.MISSING_PROVENANCE)

            if not isinstance(artifact.authority, Authority):
                return GateResult.reject(GateReason.MISSING_AUTHORITY)

            if self._profile is GatewayProfile.PRODUCTION and not (
                callable(self.authority_verifier) or callable(self.artifact_authority_verifier)
                or callable(self.artifact_grant_verifier)
            ):
                return GateResult.reject(GateReason.MISSING_AUTHORITY)

            if not isinstance(artifact.epistemic_status, EpistemicStatus):
                return GateResult.reject(GateReason.INVALID_EPISTEMIC_STATE)

            if not isinstance(artifact.scope, Scope):
                return GateResult.reject(GateReason.INVALID_SCOPE)

            if not isinstance(artifact.integrity, str) or not _HEX64.fullmatch(artifact.integrity):
                return GateResult.reject(GateReason.INTEGRITY_FAILURE)

            expected = _digest_fields(
                artifact.artifact_id,
                artifact.payload,
                artifact.provenance,
                artifact.epistemic_status,
                artifact.authority,
                artifact.scope,
            )

            if artifact.integrity != expected:
                return GateResult.reject(GateReason.INTEGRITY_FAILURE)

            # The external verifier runs only after the artifact is well-formed
            # and its integrity matches, so invalid artifacts never reach it.
            if self.authority_verifier is not None:
                refusal = self._verifier_refusal(self.authority_verifier, artifact.authority)
                if refusal is not None:
                    return refusal
            # The artifact-aware verifier also receives the verified digest. When
            # both verifiers are set, both must accept.
            if self.artifact_authority_verifier is not None:
                refusal = self._verifier_refusal(
                    self.artifact_authority_verifier, artifact.authority, expected
                )
                if refusal is not None:
                    return refusal
            if self.artifact_grant_verifier is not None:
                refusal = self._verifier_refusal(
                    self.artifact_grant_verifier, artifact.authority, artifact.signing_digest()
                )
                if refusal is not None:
                    return refusal

            return GateResult.accept(artifact)
        except Exception:
            # Any ordinary error while judging is a refusal, never a crash or an accept.
            return GateResult.reject(GateReason.INVALID_ARTIFACT)

    @staticmethod
    def _verifier_refusal(verifier: Callable[..., Any], *args: Any) -> GateResult | None:
        """Run one verifier. None means it accepted; otherwise the refusal."""
        try:
            answer = verifier(*args)
        except Exception:
            # A fault or outage in the verifier says nothing about the grant.
            return GateResult.reject(GateReason.AUTHORITY_VERIFIER_UNAVAILABLE)
        if answer is True:
            return None
        if answer is False:
            return GateResult.reject(GateReason.MISSING_AUTHORITY)
        # Neither True nor False: a malformed response is a verifier failure,
        # not evidence about the grant. Fail closed.
        return GateResult.reject(GateReason.AUTHORITY_VERIFIER_UNAVAILABLE)
