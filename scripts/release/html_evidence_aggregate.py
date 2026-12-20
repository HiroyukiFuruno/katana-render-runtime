from __future__ import annotations

import re
from pathlib import Path
from typing import cast
from collections.abc import Mapping
from html_performance_paired_stats import evaluate_paired_regression
from html_evidence_phase import _phase_sample
from html_evidence_policy import PHASES, baseline_arm_id
from html_evidence_report import _validate_report
from html_evidence_types import ArmAggregate, ComparisonAggregate, JsonObject, PhaseAggregate
from html_evidence_values import _integer, _objects, _percentile, read_json


def aggregate_reports(reports: list[JsonObject], expected: JsonObject) -> ArmAggregate:
    if not reports:
        raise ValueError("at least one report is required")
    samples: list[JsonObject] = []
    arm: str | None = None
    viewport: object = None
    for report in reports:
        report_arm, report_samples = _validate_report(report, expected)
        if arm is None:
            arm = report_arm
            viewport = report["viewport"]
        elif report_arm != arm or report["viewport"] != viewport:
            raise ValueError("reports do not share arm and viewport provenance")
        samples.extend(report_samples)
    aggregates: dict[str, PhaseAggregate] = {}
    for phase in PHASES:
        elapsed = [_phase_sample(sample, phase)[0] for sample in samples]
        rss = [_phase_sample(sample, phase)[1] for sample in samples]
        aggregates[phase] = {
            "sample_count": len(elapsed),
            "elapsed_ms": {"median": _percentile(elapsed, 0.5), "p95": _percentile(elapsed, 0.95)},
            "peak_rss_bytes": {"median": _percentile(rss, 0.5), "p95": _percentile(rss, 0.95), "max": max(rss)},
        }
    return {"arm": arm, "viewport": viewport, "sample_count": len(samples), "phases": aggregates}


def aggregate_comparison(report_paths: list[Path], expected: JsonObject) -> ComparisonAggregate:
    """交互順序の5組が揃ったときだけ集計する。"""
    grouped = _group_reports(report_paths, expected)
    return _aggregate_grouped_reports(grouped, expected)


def _group_reports(report_paths: list[Path], expected: JsonObject) -> dict[str, dict[int, JsonObject]]:
    if len(report_paths) != 10 or len({path.resolve() for path in report_paths}) != 10:
        raise ValueError("exactly ten distinct pair reports are required")
    grouped: dict[str, dict[int, JsonObject]] = {"baseline": {}, "candidate": {}}
    report_arm_for_filename = {"baseline": baseline_arm_id(expected), "candidate": "candidate"}
    pattern = re.compile(r"^(baseline|candidate)-(\d+)\.json$")
    for path in report_paths:
        match = pattern.match(path.name)
        if not match:
            raise ValueError(f"report filename must identify arm and pair: {path.name}")
        arm, pair_text = match.groups()
        pair = int(pair_text)
        if pair not in range(5) or pair in grouped[arm]:
            raise ValueError("pair reports must contain each arm exactly once for pairs 0..4")
        report = read_json(path)
        report_arm, samples = _validate_report(report, expected)
        if report_arm != report_arm_for_filename[arm] or report.get("pair_index") != pair:
            raise ValueError("report arm or pair index does not match its filename")
        sample_ids = [_integer(sample.get("sample"), "sample id") for sample in samples]
        if sample_ids != list(range(5)) or len(set(sample_ids)) != 5:
            raise ValueError("each pair must contain unique samples 0..4")
        grouped[arm][pair] = report
    if any(set(pairs) != set(range(5)) for pairs in grouped.values()):
        raise ValueError("both arms must contain all five pair reports")
    return grouped


def _aggregate_grouped_reports(
    grouped: dict[str, dict[int, JsonObject]], expected: JsonObject
) -> ComparisonAggregate:
    arms = {
        arm: aggregate_reports([grouped[arm][pair] for pair in range(5)], expected)
        for arm in grouped
    }
    comparisons: dict[str, dict[str, float]] = {}
    for phase in PHASES:
        base = arms["baseline"]["phases"][phase]
        cand = arms["candidate"]["phases"][phase]
        comparisons[phase] = {
            "elapsed_ms_delta_median": cand["elapsed_ms"]["median"] - base["elapsed_ms"]["median"],
            "elapsed_ms_delta_p95": cand["elapsed_ms"]["p95"] - base["elapsed_ms"]["p95"],
            "peak_rss_bytes_delta_median": cand["peak_rss_bytes"]["median"] - base["peak_rss_bytes"]["median"],
            "peak_rss_bytes_delta_p95": cand["peak_rss_bytes"]["p95"] - base["peak_rss_bytes"]["p95"],
        }
    return {
        "measurement_executed": all(report.get("measurement_executed") is True for reports in grouped.values() for report in reports.values()),
        "acceptance": False,
        "reason": "non-regression acceptance remains false until paired measurement policy is applied",
        "viewport": expected["viewport"],
        "arms": arms,
        "comparison": comparisons,
    }


def evaluate_measurement_policy(
    report_paths: list[Path], expected: Mapping[str, object]
) -> JsonObject:
    """raw reportからHTML性能のcanonical paired policyを再計算する。"""
    expected_object = cast(JsonObject, expected)
    grouped = _group_reports(report_paths, expected_object)
    aggregate = _aggregate_grouped_reports(grouped, expected_object)
    tests: dict[str, dict[str, JsonObject]] = {}
    for phase in PHASES:
        tests[phase] = {}
        for metric in ("elapsed_ms", "peak_rss_bytes"):
            baseline = [
                _phase_sample(sample, phase)[0 if metric == "elapsed_ms" else 1]
                for pair in range(5)
                for sample in _objects(grouped["baseline"][pair]["samples"], "baseline samples")
            ]
            candidate = [
                _phase_sample(sample, phase)[0 if metric == "elapsed_ms" else 1]
                for pair in range(5)
                for sample in _objects(grouped["candidate"][pair]["samples"], "candidate samples")
            ]
            tests[phase][metric] = evaluate_paired_regression(baseline, candidate).to_json()
    return {
        "version": "paired-wilcoxon-family-v1",
        "familyComparisons": 84 * 6 * 2,
        "familyAlpha": 0.05,
        "comparisonAlpha": 0.05 / (84 * 6 * 2),
        "tests": tests,
        "policyPass": all(
            test["detectedBad"] is False
            for phase in tests.values()
            for test in phase.values()
        ),
        "aggregate": aggregate,
        "nullDifference": 0,
        "quietLoadLimit": 0.25,
        "phaseRecords": len(PHASES) * 50,
    }
