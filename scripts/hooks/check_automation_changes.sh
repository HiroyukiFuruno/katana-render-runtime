#!/usr/bin/env bash
set -euo pipefail

uv run --no-project --with-requirements scripts/release/html-performance-requirements.lock \
  env PYTHONPATH=scripts/hooks:scripts/release:scripts/build:scripts/quality:scripts/mermaid \
  python3 -m unittest \
  validation_scope_test pre_push_test managed_validation_output_test \
  managed_scratch_interruption_test managed_scratch_cargo_test managed_scratch_survivor_test \
  os_limited_fix_check_test merge_os_limited_fix_test os_limited_fix_workflow_test draft_ci_contract_test html_performance_observer_workflow_test \
  local_html_performance_evidence_test local_macos_workflow_contract_test \
  native_coverage_reuse_test publish_crates_test release_workflow_contract_test \
  verify_ci_quality_evidence_test verify_completed_release_context_test \
  native_cli_build_producer_test.AttemptCleanupTests \
  produce_html_performance_evidence_test.CatalogProducerOperationTest.test_full_cli_holds_canonical_locks_during_production \
  produce_html_performance_evidence_test.CatalogProducerOperationTest.test_candidate_build_cli_rejects_existing_review_lock
