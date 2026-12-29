"""
TraceLite AI - Command-Line Interface
Run local-first log investigation or regression diffing from terminal or CI/CD.
"""

import argparse
import json
import sys
import uuid
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from typing import Optional, Sequence

from .ai_client import AIClient
from .diff import LogComparator
from .exporter import MarkdownExporter
from .models import DiffStatus, InvestigationReport
from .parser import LogParser


def _read_text(path_str: str) -> str:
    if path_str == "-":
        return sys.stdin.read()
    path = Path(path_str)
    if not path.exists():
        raise FileNotFoundError(f"Log file not found: {path_str}")
    return path.read_text(encoding="utf-8", errors="replace")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="tracelite",
        description="TraceLite AI — Local-first log investigation & regression diff CLI",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    # investigate subcommand
    inv = subparsers.add_parser(
        "investigate",
        help="Analyze a single log file (or '-' for stdin)",
    )
    inv.add_argument("logfile", help="Path to log file, or '-' to read from stdin")
    inv.add_argument(
        "--offline",
        action="store_true",
        help="Force deterministic heuristic mode without querying Ollama",
    )
    inv.add_argument(
        "--model",
        default="qwen2.5:0.5b",
        help="Ollama model name (default: qwen2.5:0.5b)",
    )
    inv.add_argument(
        "--host",
        default="http://localhost:11434",
        help="Ollama host URL (default: http://localhost:11434)",
    )
    inv.add_argument(
        "--format",
        choices=["markdown", "json"],
        default="markdown",
        help="Output format (default: markdown)",
    )
    inv.add_argument(
        "--output",
        "-o",
        help="Optional output file path (prints to stdout if omitted)",
    )

    # diff subcommand
    diff_cmd = subparsers.add_parser(
        "diff",
        help="Compare a baseline log against a current log to detect regressions",
    )
    diff_cmd.add_argument("baseline", help="Path to baseline (healthy/previous) log file")
    diff_cmd.add_argument("current", help="Path to current (failing/target) log file")
    diff_cmd.add_argument(
        "--format",
        choices=["markdown", "json"],
        default="markdown",
        help="Output format (default: markdown)",
    )
    diff_cmd.add_argument(
        "--output",
        "-o",
        help="Optional output file path (prints to stdout if omitted)",
    )
    diff_cmd.add_argument(
        "--fail-on-regression",
        action="store_true",
        help="Exit with code 2 if REGRESSION or DEGRADED status is detected (for CI/CD)",
    )

    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    arg_parser = build_parser()
    args = arg_parser.parse_args(argv)

    if args.command == "investigate":
        raw_text = _read_text(args.logfile)
        analysis = LogParser().parse(raw_text)
        if args.offline:
            ai_client = AIClient(base_url="http://127.0.0.1:1", model_name=args.model)
        else:
            ai_client = AIClient(base_url=args.host, model_name=args.model)
        hypothesis = ai_client.investigate(analysis)
        report = InvestigationReport(
            report_id=f"TL-{uuid.uuid4().hex[:8].upper()}",
            generated_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            analysis=analysis,
            hypothesis=hypothesis,
            raw_log_sample=raw_text[:10000],
        )

        if args.format == "json":
            rendered = json.dumps(asdict(report), indent=2, default=str)
        else:
            rendered = MarkdownExporter.export(report)

        if args.output:
            Path(args.output).write_text(rendered, encoding="utf-8")
        else:
            print(rendered)
        return 0

    if args.command == "diff":
        baseline_text = _read_text(args.baseline)
        current_text = _read_text(args.current)
        diff_report = LogComparator().compare_logs(baseline_text, current_text)

        if args.format == "json":
            rendered = json.dumps(asdict(diff_report), indent=2, default=str)
        else:
            rendered = MarkdownExporter.export_diff(diff_report)

        if args.output:
            Path(args.output).write_text(rendered, encoding="utf-8")
        else:
            print(rendered)

        if args.fail_on_regression and diff_report.status in (
            DiffStatus.REGRESSION,
            DiffStatus.DEGRADED,
        ):
            return 2
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
