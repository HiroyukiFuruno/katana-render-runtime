"""Required push workflows in addition to each renderer's main validation."""
from __future__ import annotations

from collections.abc import Callable
from typing import cast

ADDITIONAL = {
    "contract": ("contract-coverage",),
    "runtime-support": ("support-coverage",),
    "js-runtime": ("native-coverage",),
    "svg-engine": ("svg-coverage",),
    "drawio": ("drawio-coverage",),
    "plantuml": ("plantuml-coverage",),
    "mathjax": ("mathjax-coverage", "mathjax-validation", "mathjax-assets"),
    "html-native": ("html-coverage",),
    "mermaid-native": (
        "mermaid-full-scoring", "mermaid-official-browser", "mermaid-coverage",
        "mermaid-assets", "mermaid-rust-facts",
    ),
}


def required(workflow: str) -> tuple[str, ...]:
    key = workflow.removeprefix(".github/workflows/").removesuffix(".yml")
    if key not in ADDITIONAL:
        raise ValueError(f"unknown owner workflow {workflow}")
    return tuple(f".github/workflows/{name}.yml" for name in ADDITIONAL[key])


def additional_pushes(ci: dict[str, object], workflow: str,
                      verify: Callable[[int, str], dict[str, object]]) -> dict[str, object]:
    raw = ci.get("additional_pushes")
    if not isinstance(raw, dict) or set(raw) != set(required(workflow)):
        raise ValueError(f"owner CI workflow inventory differs: {workflow}")
    checked: dict[str, object] = {}
    for name in required(workflow):
        row = raw[name]
        if not isinstance(row, dict) or type(row.get("run_id")) is not int or row["run_id"] <= 0:
            raise ValueError(f"invalid owner run ID for {name}")
        checked[name] = verify(cast(int, row["run_id"]), name)
    return checked
