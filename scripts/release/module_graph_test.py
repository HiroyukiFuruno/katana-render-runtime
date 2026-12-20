"""Unit tests for the release module graph contracts."""
import unittest

import module_graph
from module_graph import ASSETS, RUNTIME

SUPPORT = "katana-render-support"
Edge = tuple[str, str, str | None]


def package(name: str, version: str = "1.0.0", dependencies: list[str] | None = None) -> dict[str, object]:
    return {"name": name, "version": version, "dependencies": dependencies or []}


def metadata(
    edges: list[Edge], versions: dict[str, str], duplicate: bool = False,
) -> dict[str, object]:
    packages = [
        {"id": name, "name": name, "version": version}
        for name, version in versions.items()
    ]
    if duplicate:
        packages.append({"id": "second", "name": SUPPORT, "version": "2.0.0"})
    nodes = []
    for name in versions:
        deps = [
            {"pkg": child, "dep_kinds": [{"kind": kind, "target": None}]}
            for parent, child, kind in edges if parent == name
        ]
        nodes.append({"id": name, "deps": deps})
    return {"packages": packages, "resolve": {"nodes": nodes}}


class ProductionEdgesTest(unittest.TestCase):
    def test_external_dependencies_are_excluded(self) -> None:
        result = module_graph.production_edges(
            [package(RUNTIME, dependencies=["support 1", "external 9"]), package("support")],
            {RUNTIME, "support"},
            set(),
        )
        self.assertEqual(result, {(RUNTIME, "support")})

    def test_product_and_dev_cycle_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            module_graph.production_edges(
                [package(RUNTIME, dependencies=["assets 1"]), package("assets", dependencies=[f"{RUNTIME} 1"])],
                {RUNTIME, "assets"},
                {"assets"},
            )

    def test_same_name_multiple_versions_are_rejected(self) -> None:
        with self.assertRaises(ValueError):
            module_graph.production_edges(
                [package(RUNTIME), package(RUNTIME, "2.0.0")], {RUNTIME}, set()
            )

    def test_dev_assets_do_not_leak_into_production_edges(self) -> None:
        result = module_graph.production_edges(
            [package(RUNTIME, dependencies=["support 1", "assets 1"]), package("support"), package("assets")],
            {RUNTIME, "support", "assets"},
            {"assets"},
        )
        self.assertEqual(result, {(RUNTIME, "support")})


class DiagramEdgesTest(unittest.TestCase):
    versions = {"katana-render-runtime-cli": "1.0.0", "katana-render-runtime": "1.0.0"}
    valid = """```mermaid
flowchart TB
CLI["katana-render-runtime-cli 1.0.0"] --> KRR["katana-render-runtime 1.0.0"]
```"""

    def test_valid_graph(self) -> None:
        self.assertEqual(module_graph.diagram_edges(self.valid, self.versions),
                         {("katana-render-runtime-cli", "katana-render-runtime")})

    def test_duplicate_node_is_rejected(self) -> None:
        text = self.valid.replace('KRR["katana-render-runtime 1.0.0"]',
                                  'KRR["katana-render-runtime 1.0.0"]\nKRR["katana-render-runtime 1.0.0"] --> CLI')
        with self.assertRaises(ValueError):
            module_graph.diagram_edges(text, self.versions)

    def test_version_mismatch_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            module_graph.diagram_edges(self.valid.replace('1.0.0"] -->', '2.0.0"] -->'), self.versions)

    def test_duplicate_edge_is_rejected(self) -> None:
        text = self.valid.replace("\n```", "\nCLI --> KRR\n```")
        with self.assertRaises(ValueError):
            module_graph.diagram_edges(text, self.versions)


class ResolvedEdgesTest(unittest.TestCase):
    versions = {RUNTIME: "1.0.0", SUPPORT: "1.0.0", ASSETS: "1.0.0"}
    production = {(RUNTIME, SUPPORT)}
    dev = {ASSETS}
    edges: list[Edge] = [(RUNTIME, SUPPORT, None), (RUNTIME, ASSETS, "dev")]

    def verify(self, edges: list[Edge], duplicate: bool = False) -> None:
        module_graph.verify_resolved_edges(
            metadata(edges, self.versions, duplicate), self.versions, self.production, self.dev
        )

    def test_valid_production_and_dev_edges(self) -> None:
        self.verify(self.edges)

    def test_reverse_edge_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            self.verify([*self.edges, (SUPPORT, RUNTIME, None)])

    def test_dev_dependency_as_normal_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            self.verify([*self.edges, (RUNTIME, ASSETS, None)])

    def test_build_edge_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            self.verify([*self.edges, (RUNTIME, SUPPORT, "build")])

    def test_same_name_different_version_is_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "duplicate Cargo identity"):
            self.verify(self.edges, duplicate=True)

    def test_unknown_dependency_kind_is_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "unknown dependency kind"):
            self.verify([*self.edges, (RUNTIME, SUPPORT, "optional")])


if __name__ == "__main__":
    unittest.main()
