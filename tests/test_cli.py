"""
Tests for TraceLite AI CLI.
"""

import json
from pathlib import Path

from tracelite.cli import main


def test_cli_investigate_offline_json(tmp_path: Path, capsys):
    log_file = tmp_path / "sample.log"
    log_file.write_text(
        "2026-12-29 12:00:00 ERROR Unhandled failure\n"
        "Traceback (most recent call last):\n"
        '  File "app.py", line 10, in main\n'
        "    1 / 0\n"
        "ZeroDivisionError: division by zero\n",
        encoding="utf-8",
    )

    rc = main(["investigate", str(log_file), "--offline", "--format", "json"])
    assert rc == 0
    captured = capsys.readouterr().out
    payload = json.loads(captured)
    assert payload["analysis"]["error_count"] >= 1
    assert payload["hypothesis"]["is_fallback"] is True


def test_cli_diff_fail_on_regression(tmp_path: Path, capsys):
    base = tmp_path / "base.log"
    curr = tmp_path / "curr.log"
    base.write_text("2026-12-29 10:00:00 INFO Healthy\n", encoding="utf-8")
    curr.write_text("2026-12-29 11:00:00 ERROR Boom\n", encoding="utf-8")

    rc = main(["diff", str(base), str(curr), "--fail-on-regression"])
    assert rc == 2
    out = capsys.readouterr().out
    assert "REGRESSION" in out
