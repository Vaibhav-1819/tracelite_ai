"""
TraceLite AI - Log Diff & Regression Comparator
Compares a baseline log against a current log to detect new regressions,
resolved issues, frequency spikes, and newly introduced stack traces.
"""

import uuid
from datetime import datetime
from typing import Dict, List

from .models import (
    DeterministicAnalysis,
    DiffStatus,
    ErrorDelta,
    ErrorGroup,
    LogDiffReport,
    StackTrace,
)
from .parser import LogParser


class LogComparator:
    """Deterministic comparator for baseline vs. current application logs."""

    def __init__(self, parser: LogParser | None = None):
        self.parser = parser or LogParser()

    def compare_logs(self, baseline_text: str, current_text: str) -> LogDiffReport:
        """Parses and compares two raw log strings (secrets are masked automatically)."""
        baseline = self.parser.parse(baseline_text or "")
        current = self.parser.parse(current_text or "")
        return self.compare_analyses(baseline, current)

    def compare_analyses(
        self,
        baseline: DeterministicAnalysis,
        current: DeterministicAnalysis,
    ) -> LogDiffReport:
        """Compares two DeterministicAnalysis objects and produces a LogDiffReport."""
        base_groups: Dict[str, ErrorGroup] = {
            g.signature: g for g in baseline.error_groups
        }
        curr_groups: Dict[str, ErrorGroup] = {
            g.signature: g for g in current.error_groups
        }

        new_errors: List[ErrorGroup] = [
            curr_groups[sig]
            for sig in curr_groups
            if sig not in base_groups
        ]
        new_errors.sort(key=lambda g: g.count, reverse=True)

        resolved_errors: List[ErrorGroup] = [
            base_groups[sig]
            for sig in base_groups
            if sig not in curr_groups
        ]
        resolved_errors.sort(key=lambda g: g.count, reverse=True)

        spiking_errors: List[ErrorDelta] = []
        reduced_errors: List[ErrorDelta] = []

        for sig, curr_g in curr_groups.items():
            if sig not in base_groups:
                continue
            base_g = base_groups[sig]
            delta = curr_g.count - base_g.count
            if delta == 0:
                continue
            pct = round((delta / base_g.count) * 100.0, 1) if base_g.count > 0 else None
            item = ErrorDelta(
                signature=sig,
                sample_message=curr_g.sample_message,
                baseline_count=base_g.count,
                current_count=curr_g.count,
                delta=delta,
                change_pct=pct,
            )
            if delta > 0:
                spiking_errors.append(item)
            else:
                reduced_errors.append(item)

        spiking_errors.sort(key=lambda d: d.delta, reverse=True)
        reduced_errors.sort(key=lambda d: d.delta)

        base_trace_keys = {
            (st.language, st.exception_type, st.exception_message)
            for st in baseline.stack_traces
        }
        new_stack_traces: List[StackTrace] = [
            st
            for st in current.stack_traces
            if (st.language, st.exception_type, st.exception_message) not in base_trace_keys
        ]

        status = self._determine_status(
            baseline=baseline,
            current=current,
            new_errors=new_errors,
            resolved_errors=resolved_errors,
            spiking_errors=spiking_errors,
            new_stack_traces=new_stack_traces,
        )

        notes = self._build_summary_notes(
            baseline=baseline,
            current=current,
            new_errors=new_errors,
            resolved_errors=resolved_errors,
            spiking_errors=spiking_errors,
            reduced_errors=reduced_errors,
            new_stack_traces=new_stack_traces,
        )

        return LogDiffReport(
            diff_id=f"TLD-{uuid.uuid4().hex[:8].upper()}",
            generated_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            status=status,
            baseline_analysis=baseline,
            current_analysis=current,
            new_errors=new_errors,
            resolved_errors=resolved_errors,
            spiking_errors=spiking_errors,
            reduced_errors=reduced_errors,
            new_stack_traces=new_stack_traces,
            summary_notes=notes,
        )

    @staticmethod
    def _determine_status(
        baseline: DeterministicAnalysis,
        current: DeterministicAnalysis,
        new_errors: List[ErrorGroup],
        resolved_errors: List[ErrorGroup],
        spiking_errors: List[ErrorDelta],
        new_stack_traces: List[StackTrace],
    ) -> DiffStatus:
        if new_errors or new_stack_traces:
            return DiffStatus.REGRESSION
        if spiking_errors or current.error_count > baseline.error_count:
            return DiffStatus.DEGRADED
        if resolved_errors or current.error_count < baseline.error_count:
            return DiffStatus.IMPROVED
        return DiffStatus.STABLE

    @staticmethod
    def _build_summary_notes(
        baseline: DeterministicAnalysis,
        current: DeterministicAnalysis,
        new_errors: List[ErrorGroup],
        resolved_errors: List[ErrorGroup],
        spiking_errors: List[ErrorDelta],
        reduced_errors: List[ErrorDelta],
        new_stack_traces: List[StackTrace],
    ) -> List[str]:
        notes: List[str] = []
        err_delta = current.error_count - baseline.error_count
        sign = "+" if err_delta > 0 else ""
        notes.append(
            f"Total errors changed from {baseline.error_count} to {current.error_count} ({sign}{err_delta})."
        )
        if new_errors:
            notes.append(
                f"Detected {len(new_errors)} new error signature(s) not seen in baseline."
            )
        if new_stack_traces:
            types = ", ".join(sorted({st.exception_type for st in new_stack_traces}))
            notes.append(
                f"Introduced {len(new_stack_traces)} new stack trace(s): {types}."
            )
        if spiking_errors:
            top = spiking_errors[0]
            notes.append(
                f"Largest frequency spike: '{top.sample_message[:70]}' (+{top.delta} occurrences)."
            )
        if resolved_errors:
            notes.append(
                f"Resolved {len(resolved_errors)} error signature(s) present in baseline."
            )
        if reduced_errors and not new_errors and not spiking_errors:
            notes.append(
                f"Observed error reduction across {len(reduced_errors)} existing signature(s)."
            )
        return notes
