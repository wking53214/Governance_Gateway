from governance_gateway.models import (
    Artifact, Authority, EpistemicStatus, GateReason, GateResult, Scope,
)


def _artifact():
    return Artifact.create(
        artifact_id="a", payload={"x": 1}, provenance={"s": "t"},
        epistemic_status=list(EpistemicStatus)[0],
        authority=Authority("me", "g"), scope=Scope.READ_ONLY,
    )


def test_results_built_by_accept_and_reject_are_consistent():
    assert GateResult.accept(_artifact()).is_consistent()
    assert GateResult.reject(GateReason.INVALID_ARTIFACT).is_consistent()


def test_a_rejection_without_a_reason_is_still_consistent():
    assert GateResult(False).is_consistent()


def test_contradictory_results_are_reported_inconsistent():
    art = _artifact()
    assert not GateResult(True).is_consistent()
    assert not GateResult(True, artifact=art, reason=GateReason.INVALID_SCOPE).is_consistent()
    assert not GateResult(False, artifact=art).is_consistent()
    assert not GateResult(1, artifact=art).is_consistent()  # type: ignore[arg-type]
    assert not GateResult(None, artifact=art).is_consistent()  # type: ignore[arg-type]
