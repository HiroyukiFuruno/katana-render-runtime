"""Read the steps actually invoked by CI for the existing text-based contract tests."""
from __future__ import annotations

import re
from pathlib import Path

from pre_split_rust_inputs import BASE, git

ROOT = Path(__file__).resolve().parents[2]
WORKFLOW = ".github/workflows/test-and-build.yml"
ACTIONS = ROOT / ".github/actions"


def legacy_ci() -> str:
    """分離前の計測手順だけを、移植照合と同じ固定コミットで検査する。"""
    return git("show", f"{BASE}:{WORKFLOW}", cwd=ROOT).decode("utf-8")


def expand_anchors(source: str) -> str:
    lines = source.splitlines()
    anchors: dict[str, str] = {}
    result = []
    for i, line in enumerate(lines):
        match = re.fullmatch(r"( +(?:-|\w+:) )([&*])(\w+)(.*)", line)
        if not match:
            result.append(line)
            continue
        prefix, kind, key, value = match.groups()
        if kind == "*":
            if value or key not in anchors:
                raise ValueError(f"unsupported CI alias {line}")
            result.append(prefix.rstrip() + anchors[key])
            continue
        if key in anchors:
            raise ValueError(f"duplicate CI anchor {key}")
        indent = len(line) - len(line.lstrip())
        end = i + 1
        while end < len(lines) and lines[end].startswith(" " * (indent + 1)):
            end += 1
        content = "\n".join([value, *lines[i + 1:end]])
        if prefix.endswith("- "):
            content = " " + content.lstrip()
            lines[i + 1] = prefix + lines[i + 1].lstrip()
        else:
            result.append(prefix.rstrip() + value)
        anchors[key] = content
    return "\n".join(result) + "\n"


def action_steps(role: str) -> str:
    action = (ACTIONS / role / "action.yml").read_text(encoding="utf-8")
    header, steps = action.split("  steps:\n", 1)
    if "  using: composite\n" not in header or "./.github/actions/" in steps:
        raise ValueError(f"unsupported CI action {role}")
    return steps.rstrip()


def expand_step(step: str) -> str:
    call = re.search(r"^      (?:- |  )uses: \./\.github/actions/([a-z-]+)$", step, re.M)
    if not call:
        return step
    role = call[1]
    nested = action_steps(role)
    if role in {"linux-contracts", "asset-tests"}:
        first, body = nested.split("\n", 1)
        if step.splitlines()[0] != first or "\n      - " in nested:
            raise ValueError("quality step identity differs")
        return step[:call.start()] + body + "\n"
    if role == "quality-evidence":
        if "if: matrix.os == 'ubuntu-latest' && always()" not in step:
            raise ValueError("evidence must cover Linux, including failure diagnostics")
        nested = nested.replace("        if: ", "        if: matrix.os == 'ubuntu-latest' && ")
    elif "\n        if:" in step or "\n        continue-on-error:" in step:
        raise ValueError(f"unexpected action guard for {role}")
    for name, expression in (
        ("inputs.platform", "matrix.platform"), ("inputs.os", "matrix.os"),
        ("inputs.outcome", "steps.mac_proof.outcome"), ("inputs.reuse", "steps.mac_proof.outputs.reuse"),
        ("inputs.result", "job.status"),
    ):
        nested = nested.replace(name, expression)
    return nested + "\n\n"


def expanded_ci() -> str:
    source = expand_anchors((ROOT / WORKFLOW).read_text(encoding="utf-8"))
    source = source.replace("steps.tools.outputs.outcome", "steps.mac_proof.outcome")
    source = source.replace("steps.tools.outputs.reuse", "steps.mac_proof.outputs.reuse")
    blocks = re.split(r"(?m)(?=^      - |^  [\w-]+:$)", source)
    return "".join(map(expand_step, blocks))
