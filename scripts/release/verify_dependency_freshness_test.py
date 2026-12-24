from __future__ import annotations

import unittest

import freshness_cases_core
import freshness_cases_final
import freshness_cases_frozen
import freshness_cases_retention_a
import freshness_cases_retention_b
import freshness_cases_rust_a
import freshness_cases_rust_b
import freshness_cases_rust_c
import freshness_cases_svg
import freshness_cases_svg_alias
import freshness_cases_transport
import freshness_cases_validation


class DependencyFreshnessTest(
    freshness_cases_validation.ValidationRevisionCases,
    freshness_cases_transport.TransportCases,
    freshness_cases_core.CoreCases,
    freshness_cases_svg.SvgPairCases,
    freshness_cases_svg_alias.SvgAliasCases,
    freshness_cases_rust_a.RustCasesA,
    freshness_cases_rust_b.RustCasesB,
    freshness_cases_rust_c.RustCasesC,
    freshness_cases_frozen.FrozenCases,
    freshness_cases_retention_a.RetentionCasesA,
    freshness_cases_retention_b.RetentionCasesB,
    freshness_cases_final.FinalCases,
    unittest.TestCase,
):
    pass


if __name__ == "__main__":
    unittest.main()
