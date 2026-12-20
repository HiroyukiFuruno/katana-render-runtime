from __future__ import annotations

import ast
import importlib.util
import re
from pathlib import Path
from ci_contract_workflow import WORKFLOW, expanded_ci


ROOT = Path(__file__).parents[2]
PR_EVENTS = ["opened", "synchronize", "reopened", "ready_for_review", "converted_to_draft"]
VERIFIER_PATH = ROOT / "scripts/release/verify_ci_quality_evidence.py"
VERIFIER_SPEC = importlib.util.spec_from_file_location("ci_evidence_verifier", VERIFIER_PATH)
assert VERIFIER_SPEC and VERIFIER_SPEC.loader
VERIFIER = importlib.util.module_from_spec(VERIFIER_SPEC)
VERIFIER_SPEC.loader.exec_module(VERIFIER)


def evaluate(expression: str, environment: dict[str, object]) -> bool:
    def resolve(path: str) -> str:
        value: object = environment
        for part in path.split("."):
            if not isinstance(value, dict):
                raise AssertionError(f"invalid workflow context path: {path}")
            value = value[part.replace("-", "_")]
        return repr(value)

    translated = re.sub(
        r"\b(?:github|needs)(?:\.[A-Za-z_][A-Za-z0-9_-]*)+\b",
        lambda match: resolve(match.group()),
        expression,
    )
    translated = re.sub(r"\btrue\b", "True", translated)
    translated = re.sub(r"\bfalse\b", "False", translated)
    translated = translated.replace("&&", " and ").replace("||", " or ")
    translated = re.sub(r"(?<!!)!(?!=)", " not ", translated)
    parsed = ast.parse(translated, mode="eval")
    allowed = (
        ast.Expression, ast.BoolOp, ast.And, ast.Or, ast.UnaryOp, ast.Not, ast.Compare,
        ast.Eq, ast.NotEq, ast.Constant, ast.Call, ast.Name, ast.Load,
    )
    if any(not isinstance(node, allowed) for node in ast.walk(parsed)):
        raise AssertionError(f"unsupported workflow condition syntax: {translated}")
    for node in ast.walk(parsed):
        if isinstance(node, ast.Call) and not isinstance(node.func, ast.Name):
            raise AssertionError(f"unsupported workflow condition function: {translated}")
        if isinstance(node, ast.Name) and node.id not in {"always", "startsWith", "contains"}:
            raise AssertionError(f"unsupported workflow condition name: {node.id}")
    return bool(
        eval(
            compile(parsed, "<workflow-if>", "eval"),
            {"__builtins__": {}},
            {
                "always": lambda: True,
                "startsWith": lambda value, prefix: str(value).startswith(str(prefix)),
                "contains": lambda value, item: str(item) in str(value),
            },
        )
    )


def workflow_job_if(path: str, job_id: str) -> str:
    source = expanded_ci() if path == WORKFLOW else (ROOT / path).read_text(encoding="utf-8")
    lines = source.splitlines()
    marker = f"  {job_id}:"
    start = lines.index(marker) + 1
    job_lines = []
    for line in lines[start:]:
        if line.startswith("  ") and not line.startswith("    "):
            break
        job_lines.append(line)
    for item in job_lines:
        if item.startswith("    if: ") and item.strip() != "if: >-":
            return item.split("if: ", 1)[1]
    condition = next(index for index, line in enumerate(job_lines) if line.strip() == "if: >-")
    expression = []
    for line in job_lines[condition + 1 :]:
        if line.startswith("      "):
            expression.append(line.strip())
        else:
            break
    return " ".join(expression)


def trigger_types(path: str) -> list[str]:
    lines = (ROOT / path).read_text(encoding="utf-8").splitlines()
    start = lines.index("  pull_request:")
    trigger = next(line.strip() for line in lines[start + 1 :] if line.startswith("    types:"))
    return re.findall(r"[a-z_]+", trigger.partition(":")[2])


def context(
    event_name: str,
    *,
    draft: bool = False,
    head_repo: str = "owner/repo",
    repository: str = "owner/repo",
    head_ref: str = "release/v1.2.3",
    push_message: str = "fix: correction",
    evidence_result: str = "success",
    validation_scope: str = "full",
    action: str = "opened",
    ref: str = "refs/heads/release/v1.2.3",
) -> dict[str, object]:
    return {
        "github": {
            "event_name": event_name,
            "event": {
                "action": action,
                "pull_request": {
                    "draft": draft,
                    "head": {"repo": {"full_name": head_repo}},
                },
                "head_commit": {"message": push_message},
            },
            "repository": repository,
            "head_ref": head_ref,
            "ref": ref,
        },
        "needs": {
            "test": {"result": evidence_result},
            "paired_performance": {"result": evidence_result},
            "validation_scope": {"outputs": {"scope": validation_scope}},
        },
    }
