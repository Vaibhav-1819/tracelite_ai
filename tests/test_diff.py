"""
Tests for LogComparator and Markdown diff export.
"""

from tracelite.diff import LogComparator
from tracelite.exporter import MarkdownExporter
from tracelite.models import DiffStatus


def test_diff_detects_regression_and_spikes():
    baseline = (
        "2026-12-29 10:00:01 INFO Service boot\n"
        "2026-12-29 10:00:05 ERROR HTTP 429 Too Many Requests from 10.0.0.1\n"
        "2026-12-29 10:00:10 ERROR Legacy cache miss on key abc\n"
    )
    current = (
        "2026-12-29 11:00:01 INFO Service boot\n"
        "2026-12-29 11:00:02 ERROR HTTP 429 Too Many Requests from 10.0.0.2\n"
        "2026-12-29 11:00:03 ERROR HTTP 429 Too Many Requests from 10.0.0.3\n"
        "2026-12-29 11:00:04 ERROR Worker crash\n"
        "Traceback (most recent call last):\n"
        '  File "worker.py", line 12, in run\n'
        "    x = 1 / 0\n"
        "ZeroDivisionError: division by zero\n"
    )

    report = LogComparator().compare_logs(baseline, current)

    assert report.status == DiffStatus.REGRESSION
    assert len(report.new_errors) >= 1
    assert len(report.new_stack_traces) == 1
    assert report.new_stack_traces[0].exception_type == "ZeroDivisionError"
    assert len(report.spiking_errors) == 1
    assert report.spiking_errors[0].delta == 1
    assert len(report.resolved_errors) == 1

    md = MarkdownExporter.export_diff(report)
    assert "Log Diff & Regression Report" in md
    assert "REGRESSION" in md
    assert "ZeroDivisionError" in md


def test_diff_improved_and_stable():
    baseline = "2026-12-29 10:00:01 ERROR Database timeout\n"
    current_clean = "2026-12-29 11:00:01 INFO All systems nominal\n"

    improved = LogComparator().compare_logs(baseline, current_clean)
    assert improved.status == DiffStatus.IMPROVED
    assert len(improved.resolved_errors) == 1

    stable = LogComparator().compare_logs(current_clean, current_clean)
    assert stable.status == DiffStatus.STABLE
