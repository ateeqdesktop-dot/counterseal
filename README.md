# CounterSeal

> **Make every AI change explainable, reviewable, and independently verifiable.**

CounterSeal is a **local-first evidence decision engine** for AI-enabled software changes. It turns test reports, security scans, evaluations, traces, and other machine evidence into a portable decision capsule with explicit claims, supporting or contradictory evidence, policy findings, approvals, and a deterministic digest.

It answers one operational question:

> **Can another engineer verify why this change was approved, what supported each claim, and what the evidence did not prove?**

CounterSeal is not a trace viewer, LLM observability platform, evaluator, replay engine, or signature-only wrapper. It is the composition and verification layer above those systems. It never calls a model, contacts a network, executes evidence, or uploads sensitive data.

## Why CounterSeal exists

AI changes are approved from fragments: a green test job, a model evaluation, a policy scan, a benchmark result, and a human comment. Existing tools make each fragment useful, but the decision boundary between those fragments is often implicit. CounterSeal makes the boundary explicit and fails closed when evidence is missing, stale, contradictory, malformed, or tampered with.

| Existing category | It answers | CounterSeal adds |
|---|---|---|
| Observability | What happened at runtime? | A reviewable claim/evidence decision |
| Evaluation harness | How did the system score? | Evidence coverage and abstention |
| Supply-chain attestation | What produced this artifact? | Whether declared claims are supported |
| Security linter | Which rules fired? | A portable decision capsule for the change |

## Quickstart

Requires Python 3.11 or newer.

```bash
git clone https://github.com/ateeqdesktop-dot/counterseal.git
cd counterseal
python -m venv .venv
. .venv/bin/activate
pip install -e '.[dev]'

counterseal seal examples/manifest.json --format markdown
counterseal seal examples/manifest.json --format json --output capsule.json
counterseal verify examples/manifest.json --format sarif --output counterseal.sarif
```

The example exits with `0` when the evidence supports the required claims. A verification failure exits with `1`; invalid usage or unsafe input exits with `2`.

## Manifest contract

A manifest declares a subject, evidence files, claims, and policy. Evidence is referenced by digest and summarized without copying arbitrary payloads into the report.

```json
{
  "version": 1,
  "subject": {"id": "checkout-agent-pr-42", "type": "ai-release"},
  "policy": {"required_kinds": ["quality", "security"]},
  "evidence": [
    {"id": "tests", "path": "tests.json", "media_type": "application/json", "producer": "pytest"}
  ],
  "claims": [
    {"id": "quality", "statement": "Regression tests pass", "kind": "quality", "evidence_ids": ["tests"]}
  ]
}
```

See the complete runnable fixture in [`examples/`](examples/) and the machine-readable contract in [`schemas/manifest-v1.schema.json`](schemas/manifest-v1.schema.json).

## Decision semantics

CounterSeal distinguishes three outcomes. **Approve** means no blocking finding was produced under the supplied policy. **Reject** means evidence was explicitly contradictory or failed integrity verification. **Abstain** means the evidence boundary is insufficient to support the requested decision, for example when a required claim kind is missing. None of these outcomes claims universal truth beyond the evidence supplied.

Every finding has a stable rule code, severity, subject, related claim/evidence IDs, remediation-oriented message, and short fingerprint. Outputs are sorted and canonically serialized so the same input produces the same decision capsule and digest.

## Reports and CI

The CLI emits Markdown for code review, JSON for downstream automation, SARIF for GitHub Code Scanning-compatible consumers, and JUnit XML for generic CI test reporting. A reusable composite action is provided at [`.github/actions/counterseal`](.github/actions/counterseal).

```yaml
- name: Verify AI change evidence
  uses: ateeqdesktop-dot/counterseal/.github/actions/counterseal@main
  with:
    manifest: counterseal.json
    format: sarif
    output: counterseal.sarif
```

For production workflows, pin actions to a commit SHA and treat the generated capsule as a build artifact. The action is intentionally thin; the core verifier remains usable without GitHub.

## Security posture

CounterSeal treats every manifest and evidence file as untrusted. It uses bounded reads, safe YAML loading when YAML support is installed, path traversal protection, safe XML parsing through the standard library, digest recomputation, and metadata-minimizing reports. URLs are recorded as references only and are never fetched. No plugins, subprocesses, model calls, or network requests are performed.

Do not place credentials, customer records, raw prompts, or model outputs in a public capsule. Store sensitive evidence privately and publish only the minimum metadata needed for independent verification.

## Architecture and roadmap

The core is a dependency-free Python domain engine organized as bounded I/O, evidence registry, claim graph, policy evaluation, decision engine, and reporters. The architecture is documented in [`docs/product-and-architecture.md`](docs/product-and-architecture.md).

The MVP includes JSON manifests, optional YAML manifests, generic JSON/SARIF/JUnit summaries, deterministic integrity checks, policies, Markdown/JSON/SARIF/JUnit reports, fixtures, tests, and a GitHub Action. Future releases can add signed Ed25519 capsules, in-toto/SLSA imports, OpenTelemetry lineage, baseline comparison, GitHub Checks annotations, policy packs, and a static browser viewer without changing the core contract.

## Development

```bash
pip install -e '.[dev]'
pytest
ruff check counterseal tests
python -m compileall counterseal
```

A useful contribution should add a positive and negative fixture, document the trust assumption it introduces, preserve deterministic output, and include a regression test. See [`CONTRIBUTING.md`](CONTRIBUTING.md) and [`SECURITY.md`](SECURITY.md).

## License

Apache-2.0. See [`LICENSE`](LICENSE).
