"""Diagnostic inventory tests; no result is admitted to the production cache."""
from __future__ import annotations

import unittest

import fingerprint_cases_environment
import fingerprint_cases_git
import fingerprint_cases_orchestration
import fingerprint_cases_quality
import fingerprint_cases_sources


class ToolFingerprintInputsTest(
    fingerprint_cases_environment.EnvironmentCases,
    fingerprint_cases_git.GitCases,
    fingerprint_cases_orchestration.OrchestrationCases,
    fingerprint_cases_quality.QualityCases,
    fingerprint_cases_sources.SourceCases,
):
    pass


if __name__ == "__main__":
    unittest.main()
