# Product and architecture

## Vision

CounterSeal creates a durable boundary between **evidence** and **claims**. It is designed for AI-enabled changes whose review inputs come from multiple independent tools. The core remains local and deterministic so a second party can verify a published capsule without running the original application or trusting a hosted control plane.

## Trust boundaries

| Boundary | Trusted | Untrusted |
|---|---|---|
| Manifest loading | CounterSeal parser and limits | Manifest fields and referenced files |
| Evidence | Recomputed bytes and bounded metadata | Producer labels, timestamps, summaries, URLs |
| Claim reasoning | Explicit links and policy rules | Natural-language assertion beyond linked evidence |
| Output | Canonical serializer and stable fingerprints | Consumer interpretation outside the documented scope |
| CI action | Pinned runtime and repository checkout | Pull-request-controlled evidence content |

## Domain model

A **subject** is the change under review. An **evidence item** is a bounded local artifact with a digest, producer, media type, timestamp, and relation. A **claim** is a statement with a stable identifier, kind, and explicit evidence links. A **policy** defines minimum claim kinds and freshness limits. A **decision capsule** is the normalized result, including findings and approvals.

The engine deliberately does not infer semantic truth from natural language. It evaluates whether the declared evidence relationships are complete, intact, fresh enough, and free from explicit contradiction. This makes abstention possible instead of turning missing evidence into a misleading green check.

## Processing pipeline

```text
load → bound → normalize → hash → summarize → link claims → apply policy → decide → report
```

The implementation uses pure functions for normalization, evaluation, and reporting. The CLI only handles argument parsing and file output. This separation enables future HTTP, pre-commit, or editor integrations without making the domain dependent on a server.

## Stability rules

The manifest version is explicit. Evidence and claim identifiers must be stable. Reports sort claims, evidence, and findings. Capsule digests are computed over canonical JSON with sorted keys and compact separators. New fields may be added in a backward-compatible version; changing decision semantics requires a manifest/capsule version bump and conformance fixtures.

## Failure taxonomy

Usage errors return exit code `2`. Verification failures return `1`. A clean approval returns `0`. Integrity mismatch and explicit contradiction produce `reject`; missing required evidence or insufficient coverage produces `abstain`. Advisory findings such as stale evidence are retained in the capsule even when they do not block the decision.

## Extension points

Adapters should return normalized summaries and must not fetch or execute anything. Planned adapters include JUnit/SARIF producers with richer result extraction, OpenTelemetry export summaries, in-toto/SLSA attestations, and signed capsule verification. Each adapter needs positive/negative fixtures and a statement of what it cannot prove.

## Performance and operations

The core is linear in bytes read and graph size. Default bounds are intentionally conservative for CI. Debug logging is opt-in and remains local. A future service can add persistence or a viewer, but the reference verifier must remain usable from a clean Python environment and must not require an account.
