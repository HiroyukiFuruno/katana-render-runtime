from __future__ import annotations

import unittest

from mac_workflow_cases_base import (
    eval_step_if as eval_step_if,
    parse_step as parse_step,
    workflow_job as workflow_job,
    workflow_job_condition as workflow_job_condition,
    workflow_steps as workflow_steps,
)
from mac_workflow_cases_evidence import EvidenceScopeCases as EvidenceScopeCases
from mac_workflow_cases_matrix import MatrixAndToolsCases as MatrixAndToolsCases
from mac_workflow_cases_parser import ParserAndConditionCases as ParserAndConditionCases
from mac_workflow_cases_quality import SourceQualityCases as SourceQualityCases


if __name__ == "__main__":
    unittest.main()
