# Contributing to CounterSeal

Thank you for improving CounterSeal. The project values small stable contracts, deterministic behavior, explicit trust boundaries, and documentation that states limitations clearly.

Before opening a pull request, install the development extras and run `pytest`, `ruff check counterseal tests`, and `python -m compileall -q counterseal`. Changes to decision semantics or the manifest contract must include a versioning note, a positive and negative fixture, and a regression test. New adapters must remain passive: they must not fetch URLs, execute commands, invoke models, or upload data.

Pull requests should explain the user problem, the contract affected, the security implication, and how determinism was preserved. Please keep public APIs small and prefer standard-library implementations in the core.
