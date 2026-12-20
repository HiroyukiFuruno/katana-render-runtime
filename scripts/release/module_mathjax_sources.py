"""Verify MathJax consumer sources against its published Cargo package."""

from __future__ import annotations

from pathlib import Path

from module_registry_sources import registry_sources

MATHJAX = "katana-render-mathjax"
REQUIRED = (
    "src/markdown/runtime_assets.rs",
    "src/renderer/runtime_path.rs",
    "src/renderer/backends/mathjax.rs",
    "src/markdown/mathjax_renderer/mod.rs",
    "src/markdown/mathjax_renderer/js_runtime.rs",
    "src/markdown/mathjax_renderer/js_runtime_scripts.rs",
    "src/markdown/mathjax_renderer/js_runtime/render_mathjax.js",
    "src/markdown/diagram_runtime/generated/mathjax-runtime.min.js",
    "src/markdown/diagram_runtime/generated/runtime-bundles.sha256",
)
SHARED_JS = (
    "src/markdown/mathjax_renderer/js_runtime/render_mathjax.js",
    "src/markdown/diagram_runtime/generated/mathjax-runtime.min.js",
)


def _canonical_nonempty(root: Path, relative: str) -> bytes:
    source = root / relative
    if not source.is_file() or source.is_symlink() or source.resolve() != source:
        raise ValueError(f"KRR MathJax source is missing or not canonical: {relative}")
    data = source.read_bytes()
    if not data:
        raise ValueError(f"KRR MathJax source is empty: {relative}")
    return data


def mathjax_sources(root: Path, directory: Path) -> dict[str, str]:
    digests = registry_sources(root, directory, MATHJAX, REQUIRED)
    for relative in SHARED_JS:
        local = _canonical_nonempty(root / "crates/katana-render-runtime", relative)
        published = _canonical_nonempty(directory, relative)
        if local != published:
            raise ValueError(f"MathJax generated source differs from published owner: {relative}")
    return digests
