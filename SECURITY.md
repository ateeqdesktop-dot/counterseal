# Security policy

## Scope

CounterSeal is an offline evidence verifier. It protects the verification process from malformed or untrusted manifest and evidence files; it does not prove that a producer, model, dataset, or deployment is inherently safe.

## Safety guarantees

The MVP bounds input sizes, uses safe YAML loading when enabled, prevents evidence paths from escaping the manifest directory, parses XML without network entities, recomputes SHA-256 digests, never follows URLs, and never executes evidence, plugins, subprocesses, or model calls. Reports intentionally omit arbitrary evidence payloads.

## Reporting a vulnerability

Please do not disclose a suspected vulnerability in a public issue. Use GitHub's private vulnerability reporting for the repository, or contact the maintainer through the email listed on the GitHub profile. Include a minimal reproduction, affected version, impact, and whether the input requires local access. Do not include real credentials, customer data, private prompts, or production traces.

## Important limitations

A valid digest proves byte integrity, not semantic correctness. A green test artifact proves only what its producer measured. CounterSeal does not authenticate producers in version 0.1.0, does not fetch or verify remote references, and does not establish causal truth from natural-language claims. Signed in-toto/SLSA and Ed25519 support is planned for a future version.
