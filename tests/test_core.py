import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from counterseal.core import CounterSealError, evaluate, junit_report, load_manifest, markdown_report, sarif_report


def write_fixture(tmp_path: Path, payload: dict, evidence: dict[str, bytes]) -> Path:
    for name, data in evidence.items():
        (tmp_path / name).write_bytes(data)
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps(payload), encoding="utf-8")
    return manifest


def base_manifest(relation="supports"):
    return {
        "version": 1,
        "subject": {"id": "demo-change", "type": "ai-release"},
        "policy": {"required_kinds": ["quality", "security"], "max_evidence_age_days": 30},
        "evidence": [
            {"id": "tests", "path": "tests.json", "media_type": "application/json", "producer": "pytest"},
            {"id": "security", "path": "security.json", "media_type": "application/json", "producer": "scanner", "relation": relation},
        ],
        "claims": [
            {"id": "quality-pass", "statement": "Regression tests pass", "kind": "quality", "evidence_ids": ["tests"]},
            {"id": "security-pass", "statement": "No blocking security findings", "kind": "security", "evidence_ids": ["security"]},
        ],
        "approvals": [{"by": "reviewer", "at": "2026-08-28T10:00:00Z"}],
    }


def test_clean_manifest_is_approved(tmp_path):
    manifest = write_fixture(tmp_path, base_manifest(), {"tests.json": b'{"status":"passed"}', "security.json": b'{"status":"passed"}'})
    data, root = load_manifest(manifest)
    result = evaluate(data, root, datetime(2026, 8, 28, tzinfo=timezone.utc))
    assert result["capsule"]["decision"]["status"] == "approve"
    assert result["exit_code"] == 0
    assert result["digest"].startswith("sha256:")


def test_digest_mismatch_rejects(tmp_path):
    payload = base_manifest()
    payload["evidence"][0]["digest"] = "sha256:" + "0" * 64
    manifest = write_fixture(tmp_path, payload, {"tests.json": b'{"status":"passed"}', "security.json": b'{"status":"passed"}'})
    data, root = load_manifest(manifest)
    result = evaluate(data, root)
    assert result["capsule"]["decision"]["status"] == "reject"
    assert any(f["code"] == "EVIDENCE_DIGEST_MISMATCH" for f in result["capsule"]["findings"])


def test_contradictory_evidence_rejects(tmp_path):
    manifest = write_fixture(tmp_path, base_manifest("contradicts"), {"tests.json": b'{"status":"passed"}', "security.json": b'{"status":"failed"}'})
    data, root = load_manifest(manifest)
    result = evaluate(data, root)
    assert result["capsule"]["decision"]["status"] == "reject"
    assert any(f["code"] == "CONTRADICTED_EVIDENCE" for f in result["capsule"]["findings"])


def test_missing_required_kind_abstains(tmp_path):
    payload = base_manifest()
    payload["claims"] = [payload["claims"][0]]
    manifest = write_fixture(tmp_path, payload, {"tests.json": b'{"status":"passed"}', "security.json": b'{"status":"passed"}'})
    data, root = load_manifest(manifest)
    result = evaluate(data, root)
    assert result["capsule"]["decision"]["status"] == "abstain"
    assert any(f["code"] == "REQUIRED_KIND_MISSING" for f in result["capsule"]["findings"])


def test_path_escape_is_rejected(tmp_path):
    payload = base_manifest()
    payload["evidence"][0]["path"] = "../outside.json"
    manifest = write_fixture(tmp_path, payload, {"security.json": b'{"status":"passed"}'})
    data, root = load_manifest(manifest)
    with pytest.raises(CounterSealError, match="escapes"):
        evaluate(data, root)


def test_reports_are_machine_readable(tmp_path):
    manifest = write_fixture(tmp_path, base_manifest(), {"tests.json": b'{"status":"passed"}', "security.json": b'{"status":"passed"}'})
    data, root = load_manifest(manifest)
    result = evaluate(data, root)
    assert "CounterSeal decision" in markdown_report(result)
    assert sarif_report(result)["version"] == "2.1.0"
    assert "testsuite" in junit_report(result)


def test_deterministic_for_same_now_and_input(tmp_path):
    manifest = write_fixture(tmp_path, base_manifest(), {"tests.json": b'{"status":"passed"}', "security.json": b'{"status":"passed"}'})
    data, root = load_manifest(manifest)
    now = datetime(2026, 8, 28, tzinfo=timezone.utc)
    assert evaluate(data, root, now) == evaluate(data, root, now)
