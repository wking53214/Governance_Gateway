from governance_gateway.models import Artifact, Authority, EpistemicStatus, Scope


def _make(payload=None):
    return Artifact.create(
        artifact_id="a",
        payload=payload if payload is not None else {"x": 1},
        provenance={"s": "t"},
        epistemic_status=list(EpistemicStatus)[0],
        authority=Authority("me", "g"),
        scope=Scope.READ_ONLY,
    )


def test_equal_artifacts_hash_equal_and_collapse_in_a_set():
    a, b = _make(), _make()
    assert a == b
    assert hash(a) == hash(b)
    assert len({a, b}) == 1


def test_different_artifacts_are_distinct_in_a_set():
    assert len({_make({"x": 1}), _make({"x": 2})}) == 2
