from __future__ import annotations

from ci_contract_workflow import expanded_ci

from draft_ci_contract_test import evaluate
from pathlib import Path
from typing import ClassVar
import importlib.util
import re
import unittest


ROOT = Path(__file__).parents[2]
CI_PATH = ROOT / ".github/workflows/test-and-build.yml"
EVIDENCE_PATH = ROOT / "scripts/release/local_macos_evidence.py"
EVIDENCE_SPEC = importlib.util.spec_from_file_location("local_macos_evidence", EVIDENCE_PATH)
assert EVIDENCE_SPEC and EVIDENCE_SPEC.loader
EVIDENCE = importlib.util.module_from_spec(EVIDENCE_SPEC)
EVIDENCE_SPEC.loader.exec_module(EVIDENCE)

# WHY: 証拠再利用時もmacOS browser契約検査に必要な実行環境を準備する。
MACOS_REUSE_REQUIRED_STEPS = {
    "Install Bun",
    "Install JavaScript dependencies",
    "Install just",
    "Install Chrome for the macOS official producer browser test",
    "Install ImageMagick for the macOS browser test",
    "Run macOS official producer browser test",
}

def workflow_job(workflow: str, job_name: str) -> str:
    jobs = workflow.split("jobs:\n", 1)[1]
    marker = f"  {job_name}:\n"
    start = jobs.index(marker)
    remainder = jobs[start + len(marker) :]
    next_job = re.search(r"^  [A-Za-z0-9_-]+:\s*$", remainder, re.MULTILINE)
    return remainder[: next_job.start()] if next_job else remainder


def workflow_steps(job: str) -> list[dict[str, str]]:
    steps: list[dict[str, str]] = []
    current: list[str] = []
    step_section = job.split("    steps:\n", 1)[1]
    for line in step_section.splitlines():
        if line.startswith("      - "):
            if current:
                steps.append(parse_step(current))
            current = [line]
        elif current and (line.startswith("        ") or not line):
            current.append(line)
        elif current:
            steps.append(parse_step(current))
            current = []
    if current:
        steps.append(parse_step(current))
    return steps


def workflow_job_condition(job: str) -> str:
    lines = job.splitlines()
    condition = lines.index("    if: >-")
    expression: list[str] = []
    for line in lines[condition + 1 :]:
        if not line.startswith("      "):
            break
        expression.append(line.strip())
    return " ".join(expression)


def parse_step(lines: list[str]) -> dict[str, str]:
    step: dict[str, str] = {}
    marker = re.match(r"\s*-\s+(name|uses):\s*(.*)$", lines[0])
    if marker:
        step[marker.group(1)] = marker.group(2).strip()
    for index, line in enumerate(lines):
        match = re.match(r"\s{8}(name|id|if|run|continue-on-error):\s*(.*)$", line)
        if match:
            key, value = match.group(1), match.group(2).strip()
            if key == "if" and value in {">-", ">"}:
                folded: list[str] = []
                for continuation in lines[index + 1 :]:
                    if not continuation.startswith("          "):
                        break
                    folded.append(continuation.strip())
                value = " ".join(folded)
            step[key] = value
    return step


def eval_step_if(
    expression: str,
    platform: str,
    os_name: str,
    outcome: str,
    reuse: str,
    html_phase: str = "final",
    *,
    event_name: str = "pull_request",
    ref: str | None = None,
) -> bool:
    actual_ref = ref or (
        "refs/pull/123/merge" if event_name == "pull_request" else "refs/heads/master"
    )
    mac_job = platform == "mac-arm64" and event_name == "pull_request"
    linux_job = (
        platform == "linux64"
        and os_name == "ubuntu-latest"
        and event_name in {"push", "workflow_dispatch"}
        and actual_ref == "refs/heads/master"
    )
    values = {
        "matrix.platform": platform,
        "matrix.os": os_name,
        "steps.mac_proof.outcome": outcome if mac_job else "skipped",
        "steps.mac_proof.outputs.reuse": reuse if mac_job else "",
        "steps.html_policy.outputs.phase": html_phase,
        "steps.native_coverage_context.outcome": "success" if linux_job else "skipped",
        "steps.native_coverage_context.outputs.context": "context.json" if linux_job else "",
        "steps.native_coverage_context.outputs.key": "coverage-key" if linux_job else "",
        "steps.native_coverage_cache_restore.outcome": "success" if linux_job else "skipped",
        "steps.native_coverage_cache_restore.outputs.cache-hit": "false" if linux_job else "",
        "steps.native_coverage_cache_verify.outcome": "skipped",
        "steps.native_coverage_cache_verify.outputs.verified": "",
        "steps.coverage.outcome": "success" if linux_job else "skipped",
    }
    translated = re.sub(
        r"\b(?:matrix|steps)(?:\.[A-Za-z_][A-Za-z0-9_-]*)+\b",
        lambda match: repr(_required_condition_value(values, match.group())),
        expression,
    )
    environment: dict[str, object] = {
        "github": {
            "event_name": event_name,
            "ref": actual_ref,
            "event": {"pull_request": {"draft": False}},
        }
    }
    translated = translated.replace("job.status", "'success'")
    translated = translated.replace("success()", "true")
    translated = translated.replace("failure()", "false")
    translated = translated.replace("cancelled()", "false")
    return evaluate(translated, environment)


def _required_condition_value(values: dict[str, str], path: str) -> str:
    if path not in values:
        raise AssertionError(f"workflow condition uses an unmodeled context path: {path}")
    return values[path]


class MacWorkflowContractBase(unittest.TestCase):
    workflow: ClassVar[str]
    test_job: ClassVar[str]
    steps: ClassVar[list[dict[str, str]]]

    @classmethod
    def setUpClass(cls) -> None:
        cls.workflow = expanded_ci()
        cls.test_job = workflow_job(cls.workflow, "test")
        cls.steps = workflow_steps(cls.test_job)
