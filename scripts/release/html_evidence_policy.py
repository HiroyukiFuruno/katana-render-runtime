from __future__ import annotations

from collections.abc import Mapping
from html_evidence_values import _object, _text, require


VIEWPORTS = ((1280, 900), (960, 720), (620, 900))
LOCK_SHA = "afab9646f4ffb8a6227d99efef26da3b5d4145532d761489492968441e1a0e17"
SOURCE_KEYS = ("inventoryDigest", "head", "index", "files", "trackedPaths", "untrackedPaths", "missingTrackedPaths")
ENDPOINT_FLAGS = ("sourceBeforeEqualsEnd", "inputsBeforeEqualsEnd", "registryBeforeEqualsEnd", "cacheBeforeEqualsEnd", "cacheUnionBeforeEqualsEnd", "cacheUnionScopeRestored", "configBeforeEqualsEnd", "preferenceBeforeEqualsEnd", "toolContextBeforeEqualsEnd")
HARNESS_ROOT = "scripts/html/performance-harness/"
DEFAULT_BASELINE_ARM_ID = "baseline-0.4.23"
REFERENCE_PARENT_ARM_ID = "reference-parent-371274ed"
NON_COMPARABLE_BASELINE_FRAGMENT_FAILURES = {
    "navigation/top/1280x900@1": "#a",
    "navigation/top/960x720@1": "#a",
    "navigation/top/620x900@1": "#a",
    "navigation/middle/1280x900@1": "#b",
    "navigation/middle/960x720@1": "#b",
    "navigation/middle/620x900@1": "#b",
    "navigation/bottom/1280x900@1": "#c",
    "navigation/bottom/960x720@1": "#c",
    "navigation/bottom/620x900@1": "#c",
    "navigation/all-toc-links/1280x900@1": "#a",
    "navigation/all-toc-links/960x720@1": "#a",
    "navigation/all-toc-links/620x900@1": "#a",
}


class PendingEvidence(ValueError):
    pass


def baseline_arm_id(expected: Mapping[str, object]) -> str:
    """期待値が選択する比較基準armを返す。旧証跡は既定で不変にする。"""
    reference = expected.get("referenceParent")
    if reference is None:
        return DEFAULT_BASELINE_ARM_ID
    value = _object(reference, "reference parent contract")
    role = value.get("role")
    legacy = role == REFERENCE_PARENT_ARM_ID and value.get("referenceKind") == "correct-parent-source"
    record_id = value.get("recordId")
    historical = (isinstance(record_id, str) and bool(record_id)
                  and role == "reference-history-" + record_id
                  and value.get("referenceKind") == "accepted-history-candidate"
                  and value.get("originalArm") == "candidate")
    fresh = (isinstance(record_id, str) and bool(record_id)
             and role == "fresh-history-source-" + record_id
             and value.get("referenceKind") == "fresh-history-source"
             and value.get("originalArm") == "candidate")
    require((legacy or historical or fresh) and value.get("publishedSdk") is False,
            "reference parent contract identity differs")
    arm_id = _text(value.get("armId"), "reference parent arm id")
    require(arm_id == role, "reference parent arm id differs")
    return arm_id


def non_comparable_baseline_fragment(expected: Mapping[str, object]) -> str | None:
    """既知の旧parent fragment拒否だけを比較不能候補として識別する。"""
    if baseline_arm_id(expected) != REFERENCE_PARENT_ARM_ID:
        return None
    catalog = expected.get("catalogCondition")
    if not isinstance(catalog, dict):
        return None
    condition_id = catalog.get("condition_id")
    if not isinstance(condition_id, str):
        return None
    expected_operation_kind = (
        "navigation-all-pointer-clicks"
        if condition_id.startswith("navigation/all-toc-links/")
        else "navigation-pointer-click"
    )
    if catalog.get("operation_kind") != expected_operation_kind:
        return None
    return NON_COMPARABLE_BASELINE_FRAGMENT_FAILURES.get(condition_id)


PHASES = ("cold_open", "warm_open", "re_display", "full_y", "post_operation", "same_session_resize")
DISPLAY_COMPLETION_PHASES = (
    "cold_open",
    "warm_open",
    "re_display",
    "post_operation",
    "same_session_resize",
)
DISPLAY_COMPLETION_LIMIT_MS = 3_000.0
