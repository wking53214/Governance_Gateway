"""signing_digest() and the optional artifact_grant_verifier hook."""

import dataclasses

import pytest

from governance_gateway import (
    Artifact, Authority, EpistemicStatus, GateReason, GatewayProfile,
    GovernanceGateway, Scope,
)


def make(actor="alice", grant="g-1", payload=None, artifact_id="a-1"):
    return Artifact.create(
        artifact_id=artifact_id, payload=payload or {"n": 1},
        provenance={"source": "human"}, epistemic_status=EpistemicStatus.INFERENCE,
        authority=Authority(actor=actor, grant=grant), scope=Scope.READ_ONLY,
    )


def test_signing_digest_ignores_the_grant_but_integrity_does_not():
    a, b = make(grant="g-1"), make(grant="g-2")
    assert a.signing_digest() == b.signing_digest()
    assert a.integrity != b.integrity


def test_signing_digest_changes_with_every_other_field():
    base = make().signing_digest()
    assert make(actor="bob").signing_digest() != base
    assert make(payload={"n": 2}).signing_digest() != base
    assert make(artifact_id="a-2").signing_digest() != base


def test_signing_digest_is_64_hex_and_never_equals_integrity():
    art = make()
    assert len(art.signing_digest()) == 64
    assert art.signing_digest() != art.integrity


class Recorder:
    def __init__(self, answer=True):
        self.answer, self.calls = answer, []

    def __call__(self, authority, digest):
        self.calls.append((authority, digest))
        return self.answer


def test_the_hook_receives_the_signing_digest_and_can_accept():
    art, rec = make(), Recorder(True)
    gw = GovernanceGateway(artifact_grant_verifier=rec)
    assert gw.evaluate(art).accepted
    assert rec.calls == [(art.authority, art.signing_digest())]


def test_false_refuses_as_missing_authority():
    result = GovernanceGateway(artifact_grant_verifier=Recorder(False)).evaluate(make())
    assert not result.accepted and result.reason == GateReason.MISSING_AUTHORITY


@pytest.mark.parametrize("answer", [1, "yes", None])
def test_a_malformed_answer_refuses_as_unavailable(answer):
    result = GovernanceGateway(artifact_grant_verifier=Recorder(answer)).evaluate(make())
    assert result.reason == GateReason.AUTHORITY_VERIFIER_UNAVAILABLE


def test_an_exception_refuses_as_unavailable():
    def boom(authority, digest):
        raise RuntimeError("down")
    result = GovernanceGateway(artifact_grant_verifier=boom).evaluate(make())
    assert result.reason == GateReason.AUTHORITY_VERIFIER_UNAVAILABLE


def test_the_hook_is_not_called_for_a_tampered_artifact():
    rec = Recorder(True)
    tampered = dataclasses.replace(make(), integrity="0" * 64)
    result = GovernanceGateway(artifact_grant_verifier=rec).evaluate(tampered)
    assert result.reason == GateReason.INTEGRITY_FAILURE and rec.calls == []


def test_production_accepts_the_hook_as_its_verifier():
    gw = GovernanceGateway(profile=GatewayProfile.PRODUCTION, artifact_grant_verifier=Recorder(True))
    assert gw.evaluate(make()).accepted


def test_production_without_any_verifier_still_refuses_to_build():
    with pytest.raises(ValueError):
        GovernanceGateway(profile=GatewayProfile.PRODUCTION)


def test_production_refuses_a_non_callable_hook():
    with pytest.raises(ValueError):
        GovernanceGateway(profile=GatewayProfile.PRODUCTION, artifact_grant_verifier="x")


def test_every_set_verifier_must_accept():
    gw = GovernanceGateway(
        authority_verifier=lambda a: True,
        artifact_grant_verifier=Recorder(False),
    )
    assert gw.evaluate(make()).reason == GateReason.MISSING_AUTHORITY
