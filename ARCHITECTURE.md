# Architecture

V0.1 intentionally has one boundary and one responsibility:

```text
caller
  ↓
Artifact
  ↓
GovernanceGateway.evaluate()
  ↓
validation
  ├── invalid → REJECT + machine-readable reason
  └── valid   → ACCEPT + same Artifact
```

The gateway validates rather than transforms.

The artifact carries:
- identity (`artifact_id`)
- payload
- provenance
- epistemic status
- explicit authority
- explicit scope
- deterministic integrity digest

The integrity digest covers all governed fields except the digest itself. This lets the gateway detect post-construction tampering without pretending that hashing provides authentication or authorization.

Future governance capabilities may be added around this boundary, but V0.1 deliberately contains no adapters on the admission path other than a verifier the caller passes in, and nothing on that path imports another repository. The optional `signet_authority` module builds such a verifier (an `artifact_grant_verifier`) from a SIGNET `verify` the caller supplies; it imports nothing from SIGNET.

The one thing that sits beside the boundary, not in it, is the optional `cns_connector` (see the README). Apart from the optional `signet_authority` adapter, which knows only SIGNET's grant format and imports nothing from it, it is the only module that knows another repository exists: it knows the shape of CNS's gate contract (`cns.gate`). The gateway never imports it, it loads CNS only when one of its functions is called, and it changes no verdict: it only re-expresses the gateway's `GateResult` as a CNS gate result at the admission (`ALPHA`) end.

## Position in ≡TACK

This repository is one of five gates on the evidence SPINE, in this order: HERALD, TIE, Conservation_Kernel, **Governance_Gateway**, CCC. Governance_Gateway is the fourth. It judges whether an artifact may be admitted; it does not extract, record, evaluate the evidence root, or write to any store.

CNS is the coordinating contract. It holds the gate shapes and combines the five verdicts into one decision, binding each to its subject. It does not replace any of the five repositories. The optional `cns_connector` is how this gateway's verdict takes its place in that contract, at the admission (`ALPHA`) end.

This is separate from the orchestrator path of `observe-perceive`, where a caller passes Governance_Gateway's sealed admission to the orchestrator. The two sequences are different workflows and should not be read as one pipeline.

## Trust model

What the gateway establishes:
- The artifact is well-formed and its fields match the integrity digest it carries. Any change to a governed field after the digest was computed is detected, unless the attacker also replaces the digest.
- The decision is one of two outcomes, and every refusal carries one reason code.

What it does not establish:
- **Authenticity.** The digest is unkeyed SHA-256, so anyone can compute a valid digest for any content. An edited artifact re-sealed by anyone passes in the default profile.
- **Authority.** With no `authority_verifier`, any well-formed authority record passes. With one, the gateway trusts the verifier's answer, and the verifier is the caller's responsibility. The one-argument verifier receives only the `Authority`. The optional `artifact_authority_verifier(authority, digest)` also receives the verified integrity digest, and the optional `artifact_grant_verifier(authority, signing_digest)` receives `Artifact.signing_digest()`; if several are set, all must accept. Expiry, revocation and issuer checks are not in this package.
- **Identity, issuance, expiry, and revocation.** The gateway core has no grant registry, key management, or signature checks; the optional `signet_authority` adapter can check a SIGNET signature through `artifact_grant_verifier`.

Profiles:
- `DEVELOPMENT` (default): no verifier required. Use for local work and tests only.
- `PRODUCTION`: refuses to construct without at least one callable verifier (any of the three verifier keywords: `authority_verifier`, `artifact_authority_verifier` or `artifact_grant_verifier`). This is a configuration guard, not proof that the verifier is trustworthy.

Ordering: the integrity check runs before the verifier. The checks run in this order: artifact type, identity, provenance, authority type, epistemic state, scope, integrity format, integrity recomputation and comparison, then the verifier or verifiers. An artifact with a bad digest never reaches the verifier. The verifier's answer counts only if it is literally `True`. Literal `False` refuses with `MISSING_AUTHORITY`. Any other return value (a malformed response) and any exception refuse with `AUTHORITY_VERIFIER_UNAVAILABLE`. The verifier itself is supplied by the caller and is not checked by this package.

Failure behavior: an ordinary error during judging returns `INVALID_ARTIFACT`. An exception from the verifier returns `AUTHORITY_VERIFIER_UNAVAILABLE`, and its text is not included in the verdict. A verifier answer of literal `False` returns `MISSING_AUTHORITY`; any other answer returns `AUTHORITY_VERIFIER_UNAVAILABLE`. Dashboard recording happens after the judgment; an exception from it is logged and never changes the verdict or reaches the caller.
