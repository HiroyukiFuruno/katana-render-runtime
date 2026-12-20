from __future__ import annotations

import copy
import os
import subprocess
from collections.abc import Iterator
from contextlib import contextmanager
from unittest.mock import patch
from typing import Any
from local_review_contract import CHECKS
from local_review_state import digest


TEST_REVIEWED_HEAD_SHA = "f" * 40


@contextmanager
def local_rtk_fixture(environment: dict[str, str]) -> Iterator[None]:
    """Run local-review Git calls through a portable test double for `rtk proxy`."""
    actual_run = subprocess.run

    def run_with_rtk(
        arguments: list[str], *args: Any, **kwargs: Any
    ) -> subprocess.CompletedProcess[str] | subprocess.CompletedProcess[bytes]:
        if arguments and arguments[0] == "/test-bin/rtk":
            if arguments[1:2] != ["proxy"]:
                raise AssertionError("test RTK invocation must use proxy")
            arguments = arguments[2:]
        return actual_run(arguments, *args, **kwargs)

    with patch.dict(os.environ, environment, clear=True), \
            patch("local_review_state.shutil.which", return_value="/test-bin/rtk"), \
            patch("local_review_state.subprocess.run", side_effect=run_with_rtk):
        yield


def inputs() -> dict[str, Any]:
    return {"source": {"base_sha": "a" * 40, "files": {"example.py": {"sha256": "b" * 64}}},
            "issues": [{"number": 89, "body_sha256": "c" * 64}],
            "model": "gpt-6.1-sol", "reasoning": "high", "schema_sha256": "d" * 64}


def review(value: dict[str, Any]) -> dict[str, Any]:
    evidence = [{"source": "example.py:1", "quote": "assert observed == expected",
                 "observation": "the assertion agrees with the requirement"}]
    return {"input_sha256": digest(value), "verdict": "PASS", "summary": "reviewed",
            "full_quality_gate": "not_run", "pending": ["full_quality_gate", "native_ci", "protected_merge"],
            "checks": {key: {"result": "verified", "reason": "verified against source",
                              "evidence": copy.deepcopy(evidence)} for key in CHECKS},
            "issues": [{"number": 89, "body_sha256": "c" * 64, "result": "verified",
                        "evidence": copy.deepcopy(evidence)}], "findings": []}


def retained_context(
    value: dict[str, Any], reviewed_head_sha: str, branch: str
) -> dict[str, Any]:
    context = {"schema": 1, "branch": branch, "input_sha256": digest(value),
               "reviewed_head_sha": reviewed_head_sha}
    return {**context, "context_sha256": digest(context)}
