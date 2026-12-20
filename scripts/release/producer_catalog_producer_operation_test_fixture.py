from __future__ import annotations

import unittest
from pathlib import Path


class CatalogProducerOperationTestFixture(unittest.TestCase):
    def _catalog_cli_fixture(
        self, temporary: str,
    ) -> tuple[Path, Path, Path, Path]:
        root = Path(temporary).resolve()
        return (root, root / "tmp/evidence", root / "capacity.json",
                root / "catalog-stage90-captures.json")

    def _catalog_cli_argv(
        self, root: Path, output: Path, capacity: Path, manifest: Path,
        checksum: str, *extra: str,
    ) -> list[str]:
        return [
            "produce_html_performance_evidence.py", "--repo", str(root),
            "--output", str(output), "--capacity-binding", str(capacity),
            "--capacity-binding-sha256", checksum, "--catalog-plan", str(manifest),
            *extra,
        ]
