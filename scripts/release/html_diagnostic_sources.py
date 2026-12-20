"""Authenticate HTML diagnostic sources against a published Cargo package."""

from __future__ import annotations

from pathlib import Path

from module_registry_sources import registry_sources


PACKAGE = "katana-render-html"
REQUIRED = (
    "Cargo.toml",
    "Cargo.lock",
    "src/lib.rs",
    "src/renderer/backends/html_interactive/tests/feature_diagnostic.rs",
    "src/renderer/backends/html_interactive/tests/toc_diagnostic.rs",
    "src/renderer/backends/html_interactive/tests/feature_diagnostic_writing_mode_geometry.rs",
    "src/renderer/backends/html_interactive/tests/chrome_interactions.rs",
    "src/markdown/chrome_font_identity_probe_tests.rs",
    "tests/fixtures/html/interaction-fidelity.html",
)


def diagnostic_sources(root: Path, directory: Path) -> dict[str, str]:
    digests = registry_sources(root, directory, PACKAGE, REQUIRED)
    relative = "tests/fixtures/html/interaction-fidelity.html"
    bundled = root / relative
    if (
        bundled.is_symlink()
        or not bundled.is_file()
        or bundled.read_bytes() != (directory / relative).read_bytes()
    ):
        raise ValueError("interaction fidelity input differs from KRR")
    return digests
