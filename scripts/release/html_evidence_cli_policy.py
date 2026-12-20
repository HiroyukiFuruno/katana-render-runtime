from __future__ import annotations

from pathlib import Path
from html_evidence_types import JsonObject, _memory_policy_kwargs
from html_evidence_values import _array, _object, require


def _require_cli_memory_v2(result: JsonObject, *, reused: bool) -> None:
    from html_performance_memory_policy import LEGACY_POLICY_VERSION

    if reused:
        require(result.get("reuseEligibility") is True, "performance reuse is not eligible")
        result = _object(result.get("measuredResult"), "reused measured result")
    require(result.get("memoryPolicyVersion") == LEGACY_POLICY_VERSION
            and type(result.get("retainedMemoryConditions")) is int
            and result.get("retainedMemoryConditions") == 84,
            "HTML performance requires v2 retained memory for all 84 conditions")


def _require_cli_retained_memory(result: JsonObject, version: str, *, reused: bool) -> None:
    if reused:
        require(result.get("reuseEligibility") is True, "performance reuse is not eligible")
        result = _object(result.get("measuredResult"), "reused measured result")
    require(result.get("memoryPolicyVersion") == version
            and type(result.get("retainedMemoryConditions")) is int
            and result.get("retainedMemoryConditions") == 84
            and len(_array(result.get("memoryPolicyAssessments"), "memory assessments")) == 84,
            f"HTML performance requires {version.removeprefix('html-memory-')} retained memory "
            "for all 84 conditions")


def _require_cli_memory_v3(result: JsonObject, *, reused: bool) -> None:
    from html_performance_memory_policy import PREVIOUS_POLICY_VERSION

    _require_cli_retained_memory(result, PREVIOUS_POLICY_VERSION, reused=reused)


def _require_cli_memory_v4(result: JsonObject, *, reused: bool) -> None:
    from html_performance_memory_policy import POLICY_VERSION

    _require_cli_retained_memory(result, POLICY_VERSION, reused=reused)


def _require_cli_memory_v5(result: JsonObject, *, reused: bool) -> None:
    from html_performance_memory_policy import ZERO_SCROLL_POLICY_VERSION

    _require_cli_retained_memory(result, ZERO_SCROLL_POLICY_VERSION, reused=reused)


def _require_cli_current_memory(result: JsonObject, *, reused: bool) -> None:
    from html_performance_memory_policy import CURRENT_ACCEPTANCE_POLICY_VERSION

    _require_cli_retained_memory(result, CURRENT_ACCEPTANCE_POLICY_VERSION, reused=reused)


def _verify_reuse_request_with_policy(
    request_path: Path,
    root: Path,
    *,
    require_memory_policy_v2: bool,
    require_memory_policy_v3: bool,
    require_memory_policy_v4: bool,
    require_memory_policy_v5: bool = False,
    require_current_memory_policy: bool = False,
) -> JsonObject:
    from html_performance_memory_policy import CURRENT_ACCEPTANCE_POLICY_VERSION
    from html_performance_source_reuse_cli import verify_reuse_request

    version = (CURRENT_ACCEPTANCE_POLICY_VERSION if require_current_memory_policy else
               "html-memory-v5" if require_memory_policy_v5 else
               "html-memory-v4" if require_memory_policy_v4 else
               "html-memory-v3" if require_memory_policy_v3 else None)
    result = verify_reuse_request(
        request_path, root, **_memory_policy_kwargs(version),
    )
    if require_memory_policy_v2:
        _require_cli_memory_v2(result, reused=True)
    if require_memory_policy_v3:
        _require_cli_memory_v3(result, reused=True)
    if require_memory_policy_v4:
        _require_cli_memory_v4(result, reused=True)
    if require_memory_policy_v5:
        _require_cli_memory_v5(result, reused=True)
    if require_current_memory_policy:
        _require_cli_current_memory(result, reused=True)
    return result
