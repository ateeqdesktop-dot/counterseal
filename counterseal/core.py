"""Pure, deterministic domain engine for CounterSeal."""
from __future__ import annotations

import hashlib
import json
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

MAX_MANIFEST_BYTES = 5 * 1024 * 1024
MAX_EVIDENCE_BYTES = 10 * 1024 * 1024
ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:/-]{0,127}$")

class CounterSealError(ValueError):
    """A safe, user-facing validation error."""

@dataclass(frozen=True)
class Finding:
    code: str
    severity: str
    message: str
    subject: str
    evidence_ids: tuple[str, ...] = ()
    claim_id: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "severity": self.severity,
            "message": self.message,
            "subject": self.subject,
            "evidence_ids": list(self.evidence_ids),
            "claim_id": self.claim_id,
            "fingerprint": hashlib.sha256(canonical_json({
                "code": self.code, "severity": self.severity, "message": self.message,
                "subject": self.subject, "evidence_ids": self.evidence_ids, "claim_id": self.claim_id,
            }).encode()).hexdigest()[:20],
        }

@dataclass(frozen=True)
class Evidence:
    id: str
    path: str | None
    media_type: str
    producer: str
    collected_at: str | None
    digest: str | None
    relation: str
    summary: dict[str, Any]
    bytes_size: int
    verified: bool

    def as_dict(self) -> dict[str, Any]:
        return {
            "id": self.id, "path": self.path, "media_type": self.media_type,
            "producer": self.producer, "collected_at": self.collected_at,
            "digest": self.digest, "relation": self.relation, "summary": self.summary,
            "bytes_size": self.bytes_size, "verified": self.verified,
        }

@dataclass(frozen=True)
class Claim:
    id: str
    statement: str
    kind: str
    evidence_ids: tuple[str, ...]
    relation: str

    def as_dict(self) -> dict[str, Any]:
        return {"id": self.id, "statement": self.statement, "kind": self.kind,
                "evidence_ids": list(self.evidence_ids), "relation": self.relation}

def canonical_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))

def sha256_bytes(data: bytes) -> str:
    return "sha256:" + hashlib.sha256(data).hexdigest()

def _check_id(value: Any, label: str) -> str:
    if not isinstance(value, str) or not ID_RE.fullmatch(value):
        raise CounterSealError(f"{label} must be a stable identifier")
    return value

def _parse_time(value: str | None) -> datetime | None:
    if value is None:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc)
    except ValueError as exc:
        raise CounterSealError(f"invalid timestamp: {value}") from exc

def _load_structured(path: Path) -> Any:
    raw = path.read_bytes()
    if len(raw) > MAX_MANIFEST_BYTES:
        raise CounterSealError("manifest exceeds the 5 MiB safety limit")
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        try:
            import yaml  # optional runtime dependency for YAML manifests
            return yaml.safe_load(raw.decode("utf-8"))
        except ImportError as exc:
            raise CounterSealError("YAML input requires the optional PyYAML dependency") from exc
        except Exception as exc:
            raise CounterSealError(f"invalid JSON or YAML: {exc}") from exc

def load_manifest(path: str | Path) -> tuple[dict[str, Any], Path]:
    manifest_path = Path(path).resolve()
    if not manifest_path.is_file():
        raise CounterSealError(f"manifest not found: {path}")
    data = _load_structured(manifest_path)
    if not isinstance(data, dict):
        raise CounterSealError("manifest root must be an object")
    if data.get("version") != 1:
        raise CounterSealError("only manifest version 1 is supported")
    return data, manifest_path.parent

def _safe_path(root: Path, value: str) -> Path:
    candidate = (root / value).resolve()
    try:
        candidate.relative_to(root.resolve())
    except ValueError as exc:
        raise CounterSealError(f"evidence path escapes manifest root: {value}") from exc
    return candidate

def _summarize(path: Path, media_type: str) -> dict[str, Any]:
    raw = path.read_bytes()
    try:
        if "json" in media_type or path.suffix.lower() == ".json":
            obj = json.loads(raw)
            if isinstance(obj, dict):
                status = obj.get("status") or obj.get("conclusion")
                return {"shape": "object", "keys": sorted(str(k) for k in obj)[:40], "status": status}
            return {"shape": type(obj).__name__, "items": len(obj) if isinstance(obj, list) else None}
        if "junit" in media_type or path.suffix.lower() == ".xml":
            root = ET.fromstring(raw)
            failures = len(root.findall(".//failure")) + len(root.findall(".//error"))
            return {"shape": root.tag, "tests": root.attrib.get("tests"), "failures": failures}
        if "sarif" in media_type:
            obj = json.loads(raw)
            results = [r for run in obj.get("runs", []) for r in run.get("results", [])]
            return {"shape": "sarif", "results": len(results), "levels": sorted({r.get("level", "warning") for r in results})}
    except (json.JSONDecodeError, ET.ParseError) as exc:
        raise CounterSealError(f"cannot summarize {path.name}: {exc}") from exc
    return {"shape": "bytes"}

def resolve_evidence(raw: dict[str, Any], root: Path) -> Evidence:
    eid = _check_id(raw.get("id"), "evidence.id")
    path_value = raw.get("path")
    if not isinstance(path_value, str):
        raise CounterSealError(f"evidence {eid} must provide a local path")
    path = _safe_path(root, path_value)
    if not path.is_file():
        raise CounterSealError(f"evidence file not found: {path_value}")
    size = path.stat().st_size
    if size > MAX_EVIDENCE_BYTES:
        raise CounterSealError(f"evidence {eid} exceeds the 10 MiB safety limit")
    media_type = str(raw.get("media_type", "application/octet-stream"))
    digest = sha256_bytes(path.read_bytes())
    expected = raw.get("digest")
    verified = expected is None or expected == digest
    return Evidence(eid, path_value, media_type, str(raw.get("producer", "unknown")),
                    raw.get("collected_at"), expected or digest, str(raw.get("relation", "supports")),
                    _summarize(path, media_type), size, verified)

def evaluate(manifest: dict[str, Any], root: Path, now: datetime | None = None) -> dict[str, Any]:
    now = now or datetime.now(timezone.utc)
    subject = manifest.get("subject")
    if not isinstance(subject, dict) or not subject.get("id"):
        raise CounterSealError("subject.id is required")
    subject_id = _check_id(subject["id"], "subject.id")
    evidence_raw = manifest.get("evidence", [])
    claims_raw = manifest.get("claims", [])
    if not isinstance(evidence_raw, list) or not isinstance(claims_raw, list):
        raise CounterSealError("evidence and claims must be arrays")
    evidences: dict[str, Evidence] = {}
    findings: list[Finding] = []
    for item in evidence_raw:
        if not isinstance(item, dict):
            raise CounterSealError("each evidence item must be an object")
        ev = resolve_evidence(item, root)
        if ev.id in evidences:
            raise CounterSealError(f"duplicate evidence id: {ev.id}")
        evidences[ev.id] = ev
        if not ev.verified:
            findings.append(Finding("EVIDENCE_DIGEST_MISMATCH", "critical", f"digest mismatch for {ev.id}", subject_id, (ev.id,)))
        collected = _parse_time(ev.collected_at)
        if collected and collected > now:
            findings.append(Finding("EVIDENCE_FROM_FUTURE", "high", f"evidence timestamp is in the future: {ev.id}", subject_id, (ev.id,)))
    claims: dict[str, Claim] = {}
    for item in claims_raw:
        if not isinstance(item, dict):
            raise CounterSealError("each claim item must be an object")
        cid = _check_id(item.get("id"), "claim.id")
        if cid in claims:
            raise CounterSealError(f"duplicate claim id: {cid}")
        ids = tuple(sorted(set(item.get("evidence_ids", []))))
        if not ids or any(eid not in evidences for eid in ids):
            missing = sorted(set(ids) - set(evidences)) or ["none"]
            findings.append(Finding("CLAIM_UNSUPPORTED", "high", f"claim {cid} has missing evidence: {', '.join(missing)}", subject_id, ids, cid))
        claims[cid] = Claim(cid, str(item.get("statement", "")), str(item.get("kind", "general")), ids, str(item.get("relation", "supports")))
        if not item.get("statement"):
            findings.append(Finding("CLAIM_EMPTY", "high", f"claim {cid} has no statement", subject_id, ids, cid))
    for claim in claims.values():
        related = [evidences[eid] for eid in claim.evidence_ids if eid in evidences]
        contradictions = [ev.id for ev in related if ev.relation == "contradicts"]
        if contradictions or claim.relation == "contradicts":
            findings.append(Finding("CONTRADICTED_EVIDENCE", "critical", f"claim {claim.id} has contradictory evidence", subject_id, tuple(contradictions), claim.id))
        for ev in related:
            collected = _parse_time(ev.collected_at)
            if collected and (now - collected).days > int(manifest.get("policy", {}).get("max_evidence_age_days", 30)):
                findings.append(Finding("STALE_EVIDENCE", "medium", f"evidence {ev.id} is outside freshness policy", subject_id, (ev.id,), claim.id))
    policy = manifest.get("policy", {})
    if not isinstance(policy, dict):
        raise CounterSealError("policy must be an object")
    required_kinds = set(policy.get("required_kinds", []))
    present_kinds = {c.kind for c in claims.values() if c.evidence_ids and c.id not in {f.claim_id for f in findings if f.code in {"CLAIM_UNSUPPORTED", "CONTRADICTED_EVIDENCE"}}}
    for kind in sorted(required_kinds - present_kinds):
        findings.append(Finding("REQUIRED_KIND_MISSING", "high", f"required claim kind is missing: {kind}", subject_id))
    if not claims:
        findings.append(Finding("NO_CLAIMS", "high", "manifest contains no claims", subject_id))
    findings.sort(key=lambda f: (f.severity, f.code, f.claim_id or "", f.subject))
    blocking = {"critical", "high"}
    decision = "approve" if not any(f.severity in blocking for f in findings) else ("reject" if any(f.code in {"EVIDENCE_DIGEST_MISMATCH", "CONTRADICTED_EVIDENCE"} for f in findings) else "abstain")
    approvals = manifest.get("approvals", [])
    capsule = {
        "capsule_version": 1,
        "subject": subject,
        "claims": [claims[k].as_dict() for k in sorted(claims)],
        "evidence": [evidences[k].as_dict() for k in sorted(evidences)],
        "policy": policy,
        "findings": [f.as_dict() for f in findings],
        "decision": {"status": decision, "approval_count": len(approvals), "rationale": "deterministic policy evaluation over supplied evidence"},
        "approvals": approvals,
    }
    digest = sha256_bytes(canonical_json(capsule).encode())
    return {"capsule": capsule, "digest": digest, "exit_code": 0 if decision == "approve" else 1}

def markdown_report(result: dict[str, Any]) -> str:
    c = result["capsule"]
    lines = [f"# CounterSeal decision: `{c['decision']['status']}`", "", f"- Capsule digest: `{result['digest']}`", f"- Subject: `{c['subject']['id']}`", f"- Claims: {len(c['claims'])}", f"- Evidence items: {len(c['evidence'])}", "", "## Claims", "", "| ID | Kind | Evidence | Statement |", "|---|---|---|---|"]
    for claim in c["claims"]:
        lines.append(f"| `{claim['id']}` | `{claim['kind']}` | {', '.join(f'`{x}`' for x in claim['evidence_ids']) or '—'} | {claim['statement']} |")
    lines += ["", "## Findings", ""]
    if c["findings"]:
        lines += [f"- **{f['severity']}** `{f['code']}` — {f['message']}" for f in c["findings"]]
    else:
        lines.append("No blocking or advisory findings.")
    lines += ["", "> CounterSeal verifies evidence relationships and integrity; it does not prove that a claim is universally true beyond the supplied evidence boundary.", ""]
    return "\n".join(lines)

def sarif_report(result: dict[str, Any]) -> dict[str, Any]:
    results = [{"ruleId": f["code"], "level": "error" if f["severity"] in {"critical", "high"} else "warning", "message": {"text": f["message"]}, "fingerprints": {"counterseal": f["fingerprint"]}} for f in result["capsule"]["findings"]]
    return {"version": "2.1.0", "$schema": "https://json.schemastore.org/sarif-2.1.0.json", "runs": [{"tool": {"driver": {"name": "CounterSeal", "version": "0.1.0"}}, "results": results}]}

def junit_report(result: dict[str, Any]) -> str:
    import xml.sax.saxutils as sax
    findings = result["capsule"]["findings"]
    body = "".join(f'<testcase classname="CounterSeal" name="{sax.escape(f["code"])}"><failure message="{sax.escape(f["message"])}" /></testcase>' for f in findings)
    if not body:
        body = '<testcase classname="CounterSeal" name="decision" />'
    return f'<testsuite name="CounterSeal" tests="{max(1, len(findings))}" failures="{len(findings)}">{body}</testsuite>\n'
