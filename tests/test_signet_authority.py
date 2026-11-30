"""The SIGNET adapter: grants are signatures over actor and artifact digest."""

import pytest

from governance_gateway import (
    Artifact, Authority, EpistemicStatus, GateReason, GatewayProfile,
    GovernanceGateway, Scope,
)
from governance_gateway.signet_authority import (
    LABEL, encode_grant, signed_bytes, signet_authority_verifier,
)

SIG = bytes(range(64))
GRANT = encode_grant("issuer-1", SIG)


class FakeSignet:
    """Accepts exactly one (data, signature) pair, like a registry with one key."""

    def __init__(self, data, signature):
        self.want = (data, signature)
        self.calls = []

    def __call__(self, data, signature):
        self.calls.append((data, signature))
        return (data, signature) == self.want


def make(actor="alice", grant=GRANT):
    return Artifact.create(
        artifact_id="a-1", payload={"n": 1}, provenance={"source": "human"},
        epistemic_status=EpistemicStatus.INFERENCE,
        authority=Authority(actor=actor, grant=grant), scope=Scope.READ_ONLY,
    )


def gateway_for(artifact):
    fake = FakeSignet(
        signed_bytes(artifact.authority.actor, artifact.signing_digest()),
        b"issuer-1:" + SIG,
    )
    gw = GovernanceGateway(
        profile=GatewayProfile.PRODUCTION,
        artifact_grant_verifier=signet_authority_verifier(fake),
    )
    return gw, fake


def test_a_grant_signed_for_this_actor_and_artifact_is_admitted():
    art = make()
    gw, fake = gateway_for(art)
    assert gw.evaluate(art).accepted
    assert len(fake.calls) == 1


def test_the_same_grant_does_not_work_for_a_different_artifact():
    art, other = make(), make()
    other = Artifact.create(
        artifact_id="a-2", payload={"n": 2}, provenance={"source": "human"},
        epistemic_status=EpistemicStatus.INFERENCE,
        authority=art.authority, scope=Scope.READ_ONLY,
    )
    gw, _ = gateway_for(art)
    result = gw.evaluate(other)
    assert not result.accepted
    assert result.reason == GateReason.MISSING_AUTHORITY


def test_the_same_grant_does_not_work_for_a_different_actor():
    art = make()
    gw, _ = gateway_for(art)
    stolen = make(actor="mallory")
    assert not gw.evaluate(stolen).accepted


@pytest.mark.parametrize("grant", [
    "review",                          # not a signature at all
    "issuer-1:" + "00" * 63,           # too short
    "issuer-1:" + "00" * 65,           # too long
    "issuer-1:" + "AB" * 64,           # uppercase hex
    "issuer-1:" + "zz" * 64,           # not hex
    ":" + "00" * 64,                   # no key id
    "bad id:" + "00" * 64,             # space in key id
    "a:b:" + "00" * 64,                # extra colon
])
def test_a_malformed_grant_is_refused_without_calling_signet(grant):
    fake = FakeSignet(b"", b"")
    check = signet_authority_verifier(fake)
    assert check(Authority("alice", grant), "0" * 64) is False
    assert fake.calls == []


@pytest.mark.parametrize("digest", ["", "0" * 63, "0" * 65, "G" * 64, "A" * 64])
def test_a_malformed_digest_is_refused(digest):
    fake = FakeSignet(b"", b"")
    assert signet_authority_verifier(fake)(Authority("alice", GRANT), digest) is False
    assert fake.calls == []


def test_only_a_literal_true_from_signet_counts():
    for answer in (1, "yes", None, [True]):
        check = signet_authority_verifier(lambda d, s, a=answer: a)
        assert check(Authority("alice", GRANT), "0" * 64) is False


def test_signed_bytes_are_unambiguous_for_awkward_actors():
    a = signed_bytes('x","digest":"y', "0" * 64)
    b = signed_bytes("x", "0" * 64)
    assert a != b
    assert a.startswith(LABEL)
    assert b"\n" not in a[len(LABEL):]


def test_a_non_callable_verify_is_rejected_at_build_time():
    with pytest.raises(TypeError):
        signet_authority_verifier("not callable")  # type: ignore[arg-type]


def test_the_adapter_never_imports_signet():
    import governance_gateway.signet_authority as mod
    source = open(mod.__file__).read()
    assert "import signet" not in source and "from signet" not in source
