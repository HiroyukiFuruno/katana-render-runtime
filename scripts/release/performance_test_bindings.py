"""検証入口を経由する単体テストの差し替え先を、静的に参照するモジュールに限定する。"""
from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
from types import ModuleType
from unittest.mock import DEFAULT, Mock, patch
from typing import TypedDict, Unpack, cast

import html_evidence_acceptance
import html_evidence_acquire
import html_evidence_aggregate
import html_evidence_artifacts
import html_evidence_attempt
import html_evidence_attempt_plan
import html_evidence_attempt_policy
import html_evidence_attempt_rows
import html_evidence_authentication
import html_evidence_baseline
import html_evidence_binary
import html_evidence_build_plan
import html_evidence_build_proof
import html_evidence_build_set
import html_evidence_bundle
import html_evidence_catalog_checks
import html_evidence_catalog_resources
import html_evidence_catalog_validation
import html_evidence_cli
import html_evidence_closure
import html_evidence_current_source
import html_evidence_diagnostic
import html_evidence_epoch_validation
import html_evidence_execution
import html_evidence_git
import html_evidence_live_programs
import html_evidence_policy
import html_evidence_program_chain
import html_evidence_program_reuse
import html_evidence_program_types
import html_evidence_provenance
import html_evidence_records
import html_evidence_reference
import html_evidence_reuse
import html_evidence_reuse_entry
import html_evidence_rss
import html_evidence_rust
import html_evidence_source
import html_evidence_summary
import html_evidence_values
import html_evidence_verification
import html_evidence_worker_identity
import html_evidence_worker_run


_READERS: dict[str, tuple[ModuleType, ...]] = {
    "Bundle": (html_evidence_acceptance, html_evidence_attempt, html_evidence_attempt_plan, html_evidence_attempt_policy, html_evidence_attempt_rows, html_evidence_baseline, html_evidence_build_set, html_evidence_bundle, html_evidence_catalog_checks, html_evidence_catalog_resources, html_evidence_catalog_validation, html_evidence_cli, html_evidence_closure, html_evidence_epoch_validation, html_evidence_execution, html_evidence_program_chain, html_evidence_program_reuse, html_evidence_reference, html_evidence_reuse, html_evidence_reuse_entry, html_evidence_rss, html_evidence_source, html_evidence_summary, html_evidence_verification, html_evidence_worker_identity, html_evidence_worker_run,),
    "LOCK_SHA": (html_evidence_build_plan, html_evidence_build_proof, html_evidence_execution, html_evidence_policy, html_evidence_source,),
    "_V3_LIVE_CACHE_BYTES": (html_evidence_live_programs,),
    "_git_output": (html_evidence_authentication, html_evidence_git, html_evidence_program_chain, html_evidence_program_reuse, html_evidence_records, html_evidence_reuse,),
    "_historical_reference_source": (html_evidence_build_proof, html_evidence_records,),
    "_issue_126_initial_rss_exception": (html_evidence_rss,),
    "_require_catalog_attempt_set": (html_evidence_acceptance, html_evidence_verification,),
    "_require_formal_release_result": (html_evidence_acceptance, html_evidence_reuse_entry, html_evidence_verification,),
    "_same_binary_v3_reuse_context": (html_evidence_build_set, html_evidence_reuse_entry, html_evidence_verification,),
    "_v3_authenticate_programs": (html_evidence_authentication, html_evidence_program_chain, html_evidence_program_reuse,),
    "_v3_live_programs": (html_evidence_epoch_validation, html_evidence_live_programs, html_evidence_program_chain, html_evidence_source,),
    "_v3_live_programs_uncached": (html_evidence_live_programs,),
    "_v3_origin_and_endpoints": (html_evidence_attempt, html_evidence_build_set, html_evidence_program_reuse, html_evidence_reuse_entry,),
    "_v3_program_source": (html_evidence_epoch_validation, html_evidence_program_chain, html_evidence_program_reuse, html_evidence_source,),
    "_validate_build_proof": (html_evidence_build_proof, html_evidence_build_set, html_evidence_reference, html_evidence_reuse, html_evidence_reuse_entry,),
    "_verified_reuse_context": (html_evidence_program_reuse, html_evidence_reuse, html_evidence_reuse_entry, html_evidence_verification,),
    "_verified_v3_reuse_context": (html_evidence_build_set, html_evidence_program_reuse, html_evidence_verification,),
    "_verify": (html_evidence_diagnostic, html_evidence_reuse_entry, html_evidence_verification,),
    "_verify_catalog_diagnostic": (html_evidence_cli, html_evidence_diagnostic,),
    "acquire": (html_evidence_acquire, html_evidence_cli,),
    "committed_records": (html_evidence_authentication, html_evidence_current_source, html_evidence_program_chain, html_evidence_program_reuse, html_evidence_records, html_evidence_reuse,),
    "current_source": (html_evidence_catalog_validation, html_evidence_current_source,),
    "evaluate_measurement_policy": (html_evidence_aggregate, html_evidence_attempt_policy,),
    "execution_binary_refs": (html_evidence_attempt_rows, html_evidence_epoch_validation, html_evidence_execution, html_evidence_worker_identity,),
    "git": (html_evidence_acquire, html_evidence_build_plan, html_evidence_build_set, html_evidence_cli, html_evidence_current_source, html_evidence_git, html_evidence_program_chain, html_evidence_program_reuse, html_evidence_program_types, html_evidence_records, html_evidence_reference, html_evidence_reuse, html_evidence_reuse_entry, html_evidence_verification,),
    "read_json": (html_evidence_acquire, html_evidence_aggregate, html_evidence_attempt_rows, html_evidence_baseline, html_evidence_binary, html_evidence_build_proof, html_evidence_bundle, html_evidence_reference, html_evidence_values,),
    "sha256": (html_evidence_acquire, html_evidence_artifacts, html_evidence_attempt, html_evidence_build_proof, html_evidence_build_set, html_evidence_bundle, html_evidence_current_source, html_evidence_provenance, html_evidence_reference, html_evidence_reuse, html_evidence_reuse_entry, html_evidence_rss, html_evidence_rust, html_evidence_values, html_evidence_verification,),
    "validate_attempt": (html_evidence_attempt, html_evidence_catalog_validation, html_evidence_verification,),
    "validate_candidate_build_proof": (html_evidence_cli, html_evidence_reference,),
    "validate_expected_builds": (html_evidence_build_set, html_evidence_catalog_validation, html_evidence_reuse_entry,),
    "verify": (html_evidence_cli, html_evidence_verification,),
}


class MockOptions(TypedDict, total=False):
    side_effect: object
    return_value: object
    wraps: object


@contextmanager
def patch_evidence(module: ModuleType, name: str, new: object = DEFAULT,
                   **kwargs: Unpack[MockOptions]) -> Iterator[Mock]:
    with ExitStack() as stack:
        if new is DEFAULT:
            mock: object = stack.enter_context(patch.object(module, name, **kwargs))
        else:
            if kwargs:
                raise TypeError("replacement values cannot be combined with mock options")
            mock = stack.enter_context(patch.object(module, name, new))
        for reader in _READERS[name]:
            stack.enter_context(patch.object(reader, name, mock))
        yield cast(Mock, mock)
