# Governance_Gateway

An adversarially tested (in-repository tests that tamper with sealed artifacts and feed it hostile values, listed in `ADVERSARIAL_TEST_REPORT.md`; no fuzzing, property-based tests or outside review), domain-independent **admission boundary** for governed artifacts. Version `0.1.0`. Stdlib only. Python ≥ 3.11. Apache-2.0, Copyright 2026 William N. King.

It answers one question: is this artifact well-formed, untampered, and carrying the fields it claims? It never repairs, rewrites or promotes an artifact.

## Authority: read this first

- **An authority record is a claim, not proof.** `Authority(actor, grant)` holds two non-empty strings. Their presence does not show that the grant was issued, is current, or permits the operation.
- **Admission is not authorization.** Admission means the artifact passed the gateway's checks. Authorization means permission to perform a specific operation. This package does not grant it.
- **DEVELOPMENT** (default) accepts any well-formed authority record without verification.
- **PRODUCTION** (`profile=GatewayProfile.PRODUCTION`) refuses to run without a caller-supplied verifier (`authority_verifier`, `artifact_authority_verifier` or `artifact_grant_verifier`) that the caller trusts. The package ships no verifier and no key.
- **`authority_verifier` receives only the `Authority`**, not the artifact, its scope, or the requested action. The optional **`artifact_authority_verifier(authority, digest)`** also receives the artifact's verified integrity digest, so a verifier you supply can bind an authority to exactly one artifact. A third hook, `artifact_grant_verifier`, is in the table under "Verifier hooks" below. If more than one is set, all must accept. None receives scope, payload or action, and the package ships no verifier or key.
- **Not implemented in the core:** issuer signatures (the optional `signet_authority` adapter, described at the end of this README, can check one), grant expiry, revocation, action or scope binding, replay protection. See `docs/AUTHORITY_CONTRACT.md` for each item's status.

See `ARCHITECTURE.md` (trust model), `SECURITY.md` (threat model and reporting), and `INVARIANTS.md` (what is guaranteed).

## Role Within ≡TACK, in authority terms

- **Does:** evaluation of one artifact's shape and integrity, and a refuse-or-accept return value. It sits at the admission door (entry end).
- **Does not:** define policy, authorize, authenticate, enforce, store, or generate durable evidence. It writes nothing and keeps no refusal log. The core does not authenticate; the optional `signet_authority` adapter (end of this README) can check a grant as a signature, only through a SIGNET `verify` the caller supplies.
- **Observability.** The optional `GateDashboard` counts accepted and rejected decisions by reason code, in memory only. It never changes a verdict, and a dashboard that fails is logged and ignored.
- **Fail behavior.** Closed on errors: an ordinary exception during evaluation is `INVALID_ARTIFACT`, and a verifier that raises or returns anything but literal `True` or `False` is `AUTHORITY_VERIFIER_UNAVAILABLE`. Open by default: the DEVELOPMENT profile accepts any well-formed authority record, and `observe-perceive` calls the gateway with no verifier.
- **Bypass conditions.** A caller can ignore a refusal. Anyone who can replace both content and its unkeyed SHA-256 digest passes. A compromised runtime defeats it.

## Where it sits in ≡TACK

≡TACK is the whole library of repositories. STACK-kernel is one separate repository and is not the same thing. Governance_Gateway is a shared admission check used in two different workflows, not a stage owned by one chain.

Three terms are used with these meanings throughout:

- **Orchestrator path**: the sequence in which `observe-perceive`'s orchestrator runs its stages when a caller invokes it. Governance_Gateway sits in front of it: the caller passes the gateway's sealed admission in.
- **Evidence SPINE**: the sequence in which a document passes through five repositories. Governance_Gateway is its **fourth** stage.
- **CNS**: the coordinating contract. It holds the gate shapes and the roster that combines the five verdicts. It does not replace any of the five repositories.

These are two different workflows. Do not call either one simply "the pipeline".

### The evidence SPINE (canonical order)

| Order | Repository | Responsibility |
|---|---|---|
| 1 | HERALD | Reads source material and extracts claims. |
| 2 | TIE | Records and connects evidence. |
| 3 | Conservation_Kernel | Evaluates the evidence root and conservation requirements. |
| 4 | **Governance_Gateway** (this repository) | Judges artifact admission and returns acceptance or refusal. |
| 5 | CCC | Evaluates admission into its evidence store and handles its own write boundary. |

CNS coordinates the five gate judgments: it binds each to the subject and coordinates the resulting decision. It is not a replacement for any of the five.

`chains/evidence_spine.py` in the CNS repository runs the spine end to end. That script, not this repository, wires it.

### The orchestrator path (what runs today)

```text
caller ── Governance_Gateway.evaluate (this repository) ── sealed admission ──┐
                                                                             ▼
observe-perceive GovernanceOrchestrator
    1. OBSERVE assesses the reading (first, in every profile)
    2. request and source-time checks; the admission's id, scope and integrity digest are recorded
    3. PERCEIVE
    4. optional containment (fortress-kernel)
    5. Conservation_Kernel verification
    6. execution approval
    7. scope check
    8. executor behind execution_guard
    9. audit-chain link
```

**Status (INSPECTED 2026-11-19 in observe-perceive's orchestrator code at `c545870`).** The orchestrator uses the gateway's result only when the caller passes one in. observe-perceive pins this repository at `c507be7`, 48 commits behind `main` on 2026-11-19. Re-checked 2026-12-09 on observe-perceive main `9106d3b`: its `pyproject.toml` still pins `c507be7`, now 64 commits behind this repository's main, and its `requirements-demo.txt` pins `ad8b644`, 51 commits behind.

### Planned design order (not running code)

```text
ADMISSION (this repository)
    → OBSERVATION   OBSERVE / interconnected_alpha
    → INTERLOCKS    interconnected_zeta
    → POLICY        PERCEIVE (observe-perceive)
    → DECISION      interconnected_beta
    → CONSERVATION  Conservation_Kernel
    → EXECUTION     caller-supplied callable / GSA-815
    → CUSTODY       interconnected_delta / sentinel_os
```

This is the design order. observe-perceive's orchestrator imports none of interconnected_alpha, interconnected_zeta, interconnected_beta, interconnected_delta, GSA-815 or sentinel_os (VERIFIED by search on 2026-11-19; searched again 2026-12-09 on observe-perceive main `9106d3b`, same result. The `sentinel_perceive_adapter`, `gsa815_observe_adapter` and `conservation_gsa815_adapter` modules there are observe-perceive's own files, not imports of those repositories).

[`observe-perceive`](https://github.com/wking53214/observe-perceive) wires this repository in through `gateway_admission_adapter.py`, which imports `GovernanceGateway` and calls `evaluate`. It passes no `authority_verifier`. A refusal here is `NOT_ADMITTED`: the artifact never reached policy. It is not a policy `REJECTED`.

Question this repository answers: *is this artifact well-formed, untampered, scoped, provenanced, and carrying an authority record?*
Question it does **not** answer: *is this request permitted under policy?* That is PERCEIVE.

### Where this fits

- **Family:** the evidence SPINE, gate 4 of 5. In CNS's spine script the gateway judges a door artifact that the script itself builds from the kernel root; the script's header says no repository ships that step. The three middle hand-offs (TIE evidence into a kernel root, a kernel root into the gateway's artifact, the document into CCC's attempt) are now also shipped as library functions in the [Spine](https://github.com/wking53214/Spine) repository (`spine.evidence`, `spine.door`, `spine.ccc`). Spine passes its own 41 tests at its pinned versions and has no running service (EXECUTED 2026-11-19 at Spine `7717f12`); it pins this repository at `1e9a064`, 13 commits behind main `e934c7f` (checked 2026-12-09). The gateway's accept or refuse goes back to the script's roster. This repository has no code that receives anything from Conservation_Kernel or hands anything to CCC.
- **Second use:** in front of observe-perceive's orchestrator path (the admission a caller passes in).
- **Shared infrastructure:** it is not owned by either chain. Neither chain imports the other's code through this repository.

### Companion repositories

- [CNS](https://github.com/wking53214/CNS): the shared gate contract. This package's optional connector (section 6) produces its gate shape.
- [Conservation_Kernel](https://github.com/wking53214/Conservation_Kernel): judges a root built from evidence. Its epistemic vocabulary differs from this gateway's, so a caller maps between them.
- [CCC](https://github.com/wking53214/CCC): the store behind the door. It has its own write-permission gate. This gateway writes nothing, so it has no write to gate.
- [HERALD](https://github.com/wking53214/HERALD) and [TIE](https://github.com/wking53214/TIE): upstream of the gateway in the spine. This package imports neither and does not read their output.
- [observe-perceive](https://github.com/wking53214/observe-perceive): the orchestrator-path consumer described above.

This repository has no runtime imports of sibling packages. The one exception is the optional CNS connector, which loads `cns.gate` only when one of its functions is called.

## What the gateway validates

### Artifact contract

| Field | Type | Requirement |
|---|---|---|
| `artifact_id` | `str` | Non-empty. Identity. |
| `payload` | JSON-like | Frozen recursively (`MappingProxyType` / tuples). |
| `provenance` | non-empty `Mapping` | Origin. An empty mapping is `MISSING_PROVENANCE`. |
| `epistemic_status` | `EpistemicStatus` | Closed vocabulary: `FACT`, `INFERENCE`, `ASSUMPTION`, `RECOMMENDATION`, `DECISION`, `UNKNOWN`. |
| `authority` | `Authority(actor, grant)` | Both strings non-empty. Presence is not issuance (section above). |
| `scope` | `Scope` | `READ_ONLY` or `EXECUTE`. Validated and preserved; enforcement belongs to the consuming orchestrator. |
| `integrity` | 64-char lowercase hex SHA-256 | Recomputed independently; a mismatch is `INTEGRITY_FAILURE`. |

Integrity is `SHA-256(canonical_json({artifact_id, payload, provenance, epistemic_status, authority, scope}))`. Canonical JSON sorts keys, uses compact separators, `ensure_ascii=False`, and `allow_nan=False`. The digest is **recomputed** on every evaluation, never trusted as a stored string.

`Artifact.create(...)` freezes, hashes, and returns a frozen artifact. `GovernanceGateway.evaluate(artifact)` re-validates types and recomputes the digest. Any ordinary error during evaluation is returned as `INVALID_ARTIFACT`, never as an accept.

Building an artifact can also raise, before any verdict exists: a payload that contains itself, a payload nested beyond the Python recursion limit (about 5,000 levels measured), or a mapping subclass whose inspection raises. No artifact is produced, so nothing can be accepted.

### Refusal vocabulary

`MISSING_PROVENANCE` · `MISSING_AUTHORITY` · `INVALID_EPISTEMIC_STATE` · `INVALID_SCOPE` · `INTEGRITY_FAILURE` · `INVALID_ARTIFACT` · `AUTHORITY_VERIFIER_UNAVAILABLE`

Seven reason codes. `GOVERNANCE_VIOLATION` was removed on 2026-11-07: nothing produced it, and it had no admission-boundary purpose.

### Layout

```
src/governance_gateway/
    gateway.py        GovernanceGateway.evaluate
    models.py         Artifact, Authority, EpistemicStatus, Scope, GateResult, digest
    dashboard.py      GateDashboard, outcome counts only
    cns_connector.py  optional CNS adapter, loaded on demand
    signet_authority.py  optional SIGNET grant adapter; imports nothing from SIGNET
tests/                adversarial, integrity-bypass, unit, dashboard, authority verifier,
                      production profile; CNS tests (independence, judged content, mapping
                      against a stand-in, connector against real CNS), grant verifier,
                      SIGNET adapter (against a stand-in for SIGNET only)
```

## What acceptance and refusal mean

- **Accepted** means the artifact passed the gateway's checks: it is well-formed, its digest matches its content, and, if a verifier is set, the verifier returned literal `True`. It does **not** mean the artifact is authenticated, that the actor is authorized to act, or that the content is true. `GateResult.artifact` is the same object that was presented, unchanged.
- **Refused** means one `GateReason` says why. Nothing is repaired.
- **Caller obligation.** A refusal is a return value. The gateway cannot stop a caller from ignoring it. Downstream enforcement of refusals and of declared scope belongs to the consuming system.

## Security model and limitations

| Claim | Reality |
|---|---|
| Integrity | Unkeyed SHA-256. Detects edits that do not also replace the digest. Anyone who can replace both content and digest passes. |
| Authority | See "Authority: read this first" at the top. Not repeated here. |
| Verifier failure | A raised exception, or any reply other than literal `True` or `False`, refuses as `AUTHORITY_VERIFIER_UNAVAILABLE`. Literal `False` refuses as `MISSING_AUTHORITY`. No verifier outcome accepts. Exception text is kept out of the verdict. |
| Production profile | Checks only that a callable exists. It does not establish that the callable is trustworthy. |
| Scope | Validated and preserved. Enforcement against downstream operations is the orchestrator's job. |
| Refusal enforcement | The gateway cannot force a caller to honour a refusal. |
| Writes and logging | Writes nothing durable. No refusal log. The optional `GateDashboard` keeps outcome counts only, which an operator may use but which are not evidence of decisions. |
| Immutability | Frozen objects are an API guarantee. They do not protect against code running in the same process. |
| Runtime | No protection against a compromised runtime. |
| Not implemented | Producer authentication, any service, authn, or rate limit. Authority items are listed at the top. |

Full threat model: `SECURITY.md`. Guarantees and their limits: `INVARIANTS.md`. Verifier contract and status of each requirement: `docs/AUTHORITY_CONTRACT.md`.

## Inputs, outputs and an example

```python
from governance_gateway import (
    Artifact, Authority, EpistemicStatus, Scope,
    GovernanceGateway, GateResult, GateReason,
)

artifact = Artifact.create(
    artifact_id="admit-001",
    payload={"action": "discharge", "subject_id": "p1"},
    provenance={"source": "ehr", "extracted_at": "2026-09-01T00:00:00Z"},
    epistemic_status=EpistemicStatus.INFERENCE,
    authority=Authority(actor="nurse.jsmith", grant="grant:shift-lead:2026-09-01"),
    scope=Scope.EXECUTE,
)
result: GateResult = GovernanceGateway().evaluate(artifact)
# result.accepted: bool
# result.artifact: Artifact | None
# result.reason: GateReason | None
```

In: an `Artifact`, or anything else, which is refused as `INVALID_ARTIFACT`. Out: a frozen `GateResult(accepted, artifact, reason)`. `accepted=True` implies `artifact` is the input and `reason is None`.

### Verifier hooks, and a PRODUCTION example

The three optional hooks, side by side (all are keyword arguments of `GovernanceGateway`; each must return literal `True` to accept; if several are set, all must accept):

| Hook | Called as | Receives |
|---|---|---|
| `authority_verifier` | `f(authority)` | the `Authority` only |
| `artifact_authority_verifier` | `f(authority, digest)` | the `Authority` and the artifact's verified integrity digest |
| `artifact_grant_verifier` | `f(authority, digest)` | the `Authority` and `Artifact.signing_digest()` (every field except the grant) |

A PRODUCTION gateway, with a verifier you supply (the check below is a placeholder; yours must check a real grant):

```python
from governance_gateway import GatewayProfile, GovernanceGateway

def my_check(authority, digest):
    return authority.actor == "nurse.jsmith"  # replace with a real check of authority.grant

gateway = GovernanceGateway(profile=GatewayProfile.PRODUCTION, artifact_authority_verifier=my_check)
```

`GovernanceGateway(profile=GatewayProfile.PRODUCTION)` with no verifier raises `ValueError`. With the artifact above, a verifier that returns `False` gives `MISSING_AUTHORITY`. Checked 2026-12-09.

Epistemic vocabulary: this gateway's `FACT`/`INFERENCE`/… is **not identical** to Conservation_Kernel's `FACT`/`OBSERVATION`/`ESTIMATED`/`CONFLICTED`/…. Adapters must map between them.

## CNS integration and compatibility (optional)

**CNS connection, at a glance (checked 2026-11-10):**
- This repository's side: `src/governance_gateway/cns_connector.py`. Optional.
- CNS's side: `cns_composition/repo_gates.py`. CNS's connection list (`contracts/cns-links.json`) marks the link two-way.
- Built: yes. Tested: yes (the real-CNS tests are the difference between the CNS-present and CNS-absent counts in the maturity table). Used by this repository's normal code path: no. Users of the connector, checked 2026-12-10: CNS's `chains/evidence_spine.py` and `chains/full_chain.py` (CNS main `ebfa813`) and Spine's `src/spine/readers.py` (Spine main `9f1e6a1`); observe-perceive imports the gateway directly. CNS's `chains` workflow checks out this repository's `main` with no pinned commit, so a change here can break that workflow without any pin moving (its scheduled run 48386342936 on 2026-12-09 checked out `e934c7f` and passed).

The package runs without CNS. Nothing is imported from CNS when the package loads, and the suite passes with CNS absent. With CNS present, `governance_gateway.cns_connector` expresses the verdict as a CNS gate result, so it can be resolved alongside other gates.

```
pip install '.[cns]'    # from a checkout of this repository
```

```python
from governance_gateway import Artifact, Authority, EpistemicStatus, Scope
from governance_gateway.cns_connector import evaluate_to_cns
from cns.gate import resolve

artifact = Artifact.create(
    artifact_id="a-1", payload={"message": "hello"}, provenance={"source": "human"},
    epistemic_status=EpistemicStatus.INFERENCE,
    authority=Authority(actor="alice", grant="review"), scope=Scope.READ_ONLY,
)
verdict = evaluate_to_cns(artifact)   # a cns.gate.GateResult, bound to the artifact
resolve([verdict])                    # PASS or TERMINAL_BREACH, fail-closed
```

| Governance_Gateway | CNS |
|---|---|
| Judges the admission door (CNS gate position ALPHA, the entry end, unrelated to the interconnected_alpha repository), before policy, decision or execution exist for the artifact. | `ALPHA` gate. The connector produces no outcome end, so `cns_chain(...).complete()` is `False` by design. |
| `accepted` | `PASS`, empty `reason`. |
| Refused, any `GateReason` | `TERMINAL_BREACH`, `reason` is the `GateReason` value unchanged. Never `RETRY`: the gateway never repairs or re-renders. |
| Native verdict that contradicts itself, or is bound to another artifact, or has a non-bool `accepted` | `TERMINAL_BREACH` with reason `INCONSISTENT_VERDICT`. A refusal with no reason is still a refusal (`NO_REASON_GIVEN`). |
| Judged content | `subject` is the `artifact_id` (or `"artifact"`). `subject_digest` covers the six governed fields **and the stored `integrity`**, at any depth or size up to the bounds below. |

How content is made digestible: scalars are read as the plain built-in values they hold, never through a subclass's methods. A mapping key that is not plain text is described, not stringified, and insertion order never reaches the digest. Containers nested more than 32 levels deep, or holding more than 10,000 values in one field, are replaced by a SHA-256 of the whole subtree, computed without recursion, with each shared node visited once. Drift below the bound is still caught. What cannot be described faithfully gets a tagged stand-in, never an exception: a non-artifact (its type), NaN, an over-long integer, a lone surrogate, an unsupported type, a missing attribute, a circular structure (the whole field), and a value whose inspection raises. The digest is tamper-evidence, not authentication.

The connector translates and decides nothing. If the gateway itself raises, the connector raises too. That is never a `PASS`.

Without CNS, the connector's functions raise `CnsNotInstalled` with the install command. The same error appears when CNS is installed but cannot be imported or lacks the names the connector uses. The connector checks for `GateChain`, `GateOutcome`, `GatePosition`, `GateResult` and `subject_digest`. It does not check a version number.

**CNS compatibility, three separate facts:**
- **Tested and pinned:** CNS v5.0.0 (`pyproject.toml`). The version the tests run against.
- **Declared minimum interface:** none declared as a version number. The connector declares the names above. A code comment says `subject_digest` arrived in CNS 1.2.0. That is **not verified** here.
- **Verified compatibility range:** v5.0.0 (the pinned version, 532 passed on 2026-12-30), v4.5.1 (the pin before it, 532 passed on 2026-12-23), v4.4.0 (the pin before that, 532 passed on 2026-12-09), v4.3.0 (the pin before v4.4.0, since 2026-11-29), v4.2.0 (the pin before v4.3.0, 493 passed on 2026-11-27 with `GOVERNANCE_GATEWAY_REQUIRE_CNS=1`) and v4.1.0 (the pin before that). Other versions, including v4.0.0 and v3.0.0, are not verified by the current tests. The test double also needs CNS 4.1.0's `retry_kind` field, which v4.0.0 does not have.

| Test file | Needs CNS? | Runs in CI? |
|---|---|---|
| `test_cns_independence.py`, `test_cns_judged_content.py`, `test_cns_mapping_double.py` | No (mapping tests use `tests/cns_gate_double.py`, a stand-in) | Yes, everywhere |
| `test_cns_connector.py` | Yes; skips without CNS. Also checks the stand-in is no looser than the real contract. | Yes, in the `cns` job |

With `GOVERNANCE_GATEWAY_REQUIRE_CNS=1`, a missing CNS fails the run instead of skipping it.

## Installation, examples and testing

```
pip install -e ".[test]" && pytest
```

Runnable library. Not a deployed service.

## Maturity, gaps and release status

Snapshot labels. The two current rows were checked 2026-12-10 against `f978555` (only documentation changed since `e934c7f`); the older rows are dated results. Each result below states where it was produced.

| What | Source and state |
|---|---|
| **Current main** `f978555` | CI green on Python 3.11 and 3.12, with and without CNS (workflow run 48410368318, four jobs, all success), checked against the GitHub API on 2026-12-10. `e934c7f` was green the same way, checked 2026-12-09. |
| **Local clean-environment run** `f978555` | Not CI. With CNS v4.4.0 installed and `GOVERNANCE_GATEWAY_REQUIRE_CNS=1`: 532 passed, 0 failed. With CNS not installed: 341 passed, 1 skipped (the real-CNS connector module). Run 2026-12-10, Python 3.13 (the same counts were measured at `e934c7f` on 2026-12-09). |
| **Historical** `5dead3c` | Local run 2026-11-16 with CNS v4.0.0 installed and `GOVERNANCE_GATEWAY_REQUIRE_CNS=1`: 493 passed, 0 failed. With the `cns` import blocked: 302 passed, 1 skipped. Not a current result. |
| **Historical** `234fbf3` | Counts were 465 and 274 at that commit. Not a current result. |
| **Historical** `cd9cc62` | Counts were 459 and 268 at that commit. Earlier CI green there. Not a current result. |
| **Historical** evidence-spine run, 2026-11-10 | Re-run locally, not CI: CNS `03eca66`, HERALD `63ed11b`, TIE `5a0dc59`, Conservation_Kernel `a03f237`, CCC `f3ce7a3`, Governance_Gateway `234fbf3`. Exit 0, 56 results ok, 3 recorded GAPs. |
| **Historical** evidence-spine run, 2026-11-07 | Same script, 56 scenarios, exit 0, 3 GAPs, Governance_Gateway at `1bede83`. Superseded by the 2026-11-10 row. |
| **EXECUTED 2026-11-17** at `b976e60` | Phase 2 review re-run, local, Python 3.13, `GOVERNANCE_GATEWAY_REQUIRE_CNS=1`. Against tag v4.0.0 (the pin then): 493 passed, 0 failed. Against the newer tag v4.1.0: 492 passed, 1 failed. The failure is `tests/test_cns_connector.py::test_the_test_double_is_no_looser_than_the_real_contract`: CNS 4.1.0's `GateResult` has a `retry_kind` field that the test double `tests/cns_gate_double.py` does not have. Without CNS: 302 passed, 1 skipped. First seen 2026-11-15 against CNS `5ad55ce`. The test was not edited. Resolved on branch `code/pin-cns-4.1.0`: the double now has `retry_kind`, the pin is v4.1.0, and the suite gives 493 passed with CNS v4.1.0 and 302 passed, 1 skipped without CNS (EXECUTED 2026-11-19, local, not CI). Not run: CI. |
| Version and release | `0.1.0`, untagged. Tagging is the owner's decision. |
| CNS pin | The optional `cns` extra is pinned to v5.0.0 in `pyproject.toml`. |
| SIGNET adapter | `signet_authority` is tested here only against a stand-in for SIGNET. No test in this repository runs it against a real SIGNET registry and key. |
| Python floor | `Authority \| None` union syntax requires 3.11. Sibling projects differ: checked 2026-12-09 in local checkouts, CNS, fortress-kernel, SIGNET and the interconnected_* repositories declare 3.10 or newer, while most others (for example CCC, Spine, GEMS, DIT) declare 3.11 or newer. |

Known gaps: the authority items listed under "Security model and limitations"; CNS versions other than 4.1.0 to 4.4.0 are unverified.

## Optional: signed grants through SIGNET

The core still ships no verifier and no key handling. `governance_gateway.signet_authority.signet_authority_verifier(verify)` turns a SIGNET `verify(data, signature) -> bool` into an `artifact_grant_verifier`, a third optional hook that receives `Artifact.signing_digest()`: every field except the grant, so the grant can sign it (the integrity digest covers the grant and cannot be signed by it). A grant is `key_id:` plus 128 lowercase hex characters. The operator pins the issuer in the SIGNET registry, with a purpose whose label is `signet_authority.LABEL`.

Designed to cover a pinned issuer (R1), a verified signature (R2), and one grant per actor and artifact. The pinned issuer and the signature check are SIGNET's work; this repository tests the adapter only against a stand-in for SIGNET (`FakeSignet` in `tests/test_signet_authority.py`), and no other repository calls the adapter (GitHub code search, 2026-12-10). Does not cover expiry (R3), action (R6), scope (R7) or replay (R8). Admission is still not authorization. The default profile is unchanged and accepts any well-formed grant. What the adapter needs at runtime: a SIGNET `verify(data, signature) -> bool` that you build yourself (for example with `signet.verify.verifier(registry, purpose)`), with a purpose that registers the label `governance-gateway-authority/1\n`. The adapter imports nothing from SIGNET, so the package stays stdlib only.
