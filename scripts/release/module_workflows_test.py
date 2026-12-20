from __future__ import annotations

import unittest

from module_proof import EXPECTED
from module_workflows import additional_pushes, required


class ModuleWorkflowTests(unittest.TestCase):
    def test_complete_repositories(self) -> None:
        for _, repo, workflow in EXPECTED.values():
            with self.subTest(repo=repo):
                extra = required(workflow)
                self.assertNotIn(workflow, extra)
                self.assertEqual(len(extra), len(set(extra)))
                self.assertTrue(any("coverage" in name for name in extra))
                if repo.endswith("mermaid"):
                    self.assertEqual(len(extra), 5)
                    self.assertIn(".github/workflows/mermaid-full-scoring.yml", extra)

    def test_missing_invalid_or_extra_evidence(self) -> None:
        workflow = ".github/workflows/drawio.yml"
        path, = required(workflow)
        for evidence in ({}, {path: {"run_id": True}}, {path: {"run_id": 1}, workflow: {"run_id": 2}}):
            with self.subTest(evidence=evidence), self.assertRaises(ValueError):
                additional_pushes({"additional_pushes": evidence}, workflow, self.unexpected)

    def unexpected(self, run_id: int, path: str) -> dict[str, object]:
        self.fail(f"unexpected run {run_id} for {path}")

    def test_checked_values_are_returned(self) -> None:
        workflow = ".github/workflows/svg-engine.yml"
        path, = required(workflow)
        evidence = {path: {"run_id": 42}}
        result = additional_pushes({"additional_pushes": evidence}, workflow,
                                   lambda number, name: {"id": number, "name": name})
        self.assertEqual(result, {path: {"id": 42, "name": path}})


if __name__ == "__main__":
    unittest.main()
