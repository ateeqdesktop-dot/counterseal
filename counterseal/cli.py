from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .core import CounterSealError, evaluate, junit_report, load_manifest, markdown_report, sarif_report

EXIT_USAGE = 2

def _write(value: str, output: str | None) -> None:
    if output:
        Path(output).write_text(value, encoding="utf-8")
    else:
        sys.stdout.write(value)

def _run(manifest_path: str, fmt: str, output: str | None) -> int:
    manifest, root = load_manifest(manifest_path)
    result = evaluate(manifest, root)
    if fmt == "json":
        text = json.dumps({**result["capsule"], "capsule_digest": result["digest"]}, ensure_ascii=False, indent=2) + "\n"
    elif fmt == "markdown":
        text = markdown_report(result)
    elif fmt == "sarif":
        text = json.dumps(sarif_report(result), ensure_ascii=False, indent=2) + "\n"
    elif fmt == "junit":
        text = junit_report(result)
    else:
        raise CounterSealError(f"unsupported format: {fmt}")
    _write(text, output)
    return result["exit_code"]

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="counterseal", description="Offline evidence-backed decision verification for AI changes")
    sub = parser.add_subparsers(dest="command", required=True)
    for command in ("seal", "verify"):
        p = sub.add_parser(command, help="evaluate and emit a deterministic decision capsule")
        p.add_argument("manifest", help="path to a CounterSeal JSON or YAML manifest")
        p.add_argument("--format", choices=("json", "markdown", "sarif", "junit"), default="markdown")
        p.add_argument("--output", help="write output to a file instead of stdout")
    p = sub.add_parser("inspect", help="print a compact capsule summary")
    p.add_argument("capsule", help="path to a JSON capsule emitted by seal")
    return parser

def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command in {"seal", "verify"}:
            return _run(args.manifest, args.format, args.output)
        data = json.loads(Path(args.capsule).read_text(encoding="utf-8"))
        print(json.dumps({"subject": data.get("subject", {}).get("id"), "decision": data.get("decision", {}).get("status"), "findings": len(data.get("findings", [])), "capsule_digest": data.get("capsule_digest")}, indent=2))
        return 0
    except (CounterSealError, OSError, json.JSONDecodeError) as exc:
        print(f"counterseal: {exc}", file=sys.stderr)
        return EXIT_USAGE

if __name__ == "__main__":
    raise SystemExit(main())
