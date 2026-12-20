"""Native Mermaid consumers in the renderer package selected by KRR."""
from __future__ import annotations

from pathlib import Path

from module_registry_sources import registry_sources

MERMAID = "katana-render-mermaid"
BASE = "src/markdown/mermaid_renderer/"
RUST = (
    "mod.rs",
    "render.rs",
    "js_runtime_scripts.rs",
    "js_runtime.rs",
    "js_runtime_native_width_tests.rs",
    "js_runtime_native_width_c4_description_tests.rs",
    "js_runtime_native_width_c4_tests.rs",
    "js_runtime_native_width_ishikawa_tests.rs",
    "js_runtime_native_width_helpers.rs",
    "js_runtime_native_width_oracle_boundary_tests.rs",
)
FIXTURES = (
    "en/08-02-c4-context-full.md", "en/08-03-c4-container.md",
    "ja/08-02-c4.md", "ja/09-02-architecture-beta.md", "ja/13-01-3.md", "ja/13-02-4.md",
)
TRACES = ("js_runtime_native_width_trace.js", "js_runtime_native_width_bbox_trace.js")


def mermaid_sources(root: Path, directory: Path) -> dict[str, str]:
    required = tuple(BASE + name for name in (*RUST, *TRACES))
    fixtures = tuple("tests/fixtures/mermaid/" + name for name in FIXTURES)
    digests = registry_sources(root, directory, MERMAID, required + fixtures)
    for relative in fixtures:
        fixture = root / relative
        if (not fixture.is_file() or fixture.resolve() != fixture
                or fixture.read_bytes() != (directory / relative).read_bytes()):
            raise ValueError(f"Mermaid width fixture differs: {relative}")
    for name in TRACES:
        original = directory / BASE / name
        trace = root / "crates/katana-render-runtime" / BASE / name
        if not trace.is_file() or trace.resolve() != trace or trace.read_bytes() != original.read_bytes():
            raise ValueError(f"Mermaid trace differs from published owner: {name}")
    return digests
