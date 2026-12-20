from __future__ import annotations

import importlib.util
import unittest
from unittest.mock import patch
from pathlib import Path


SPEC = importlib.util.spec_from_file_location("module_proof", Path(__file__).with_name("module_proof.py"))
assert SPEC and SPEC.loader
module = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(module)


class ModuleProofTest(unittest.TestCase):
    def test_lock_rejects_unregistered_renderer(self) -> None:
        with self.assertRaisesRegex(ValueError, "unregistered katana renderer"):
            module.lock_matches({}, [{"name": "katana-render-unknown", "version": "1.0.0"}])

    def test_lock_rejects_same_name_different_version(self) -> None:
        row = {"version": "0.1.0", "checksum": "a" * 64}
        packages = [
            {"name": "katana-render-contract", "version": "0.1.0", "source": module.REGISTRY, "checksum": "a" * 64},
            {"name": "katana-render-contract", "version": "0.2.0", "source": module.REGISTRY, "checksum": "b" * 64},
        ]
        self.assertFalse(module.lock_matches({"katana-render-contract": row}, packages)["katana-render-contract"])

    def test_lock_rejects_non_registry_source(self) -> None:
        row = {"version": "0.1.0", "checksum": "a" * 64}
        packages = [{"name": "katana-render-contract", "version": "0.1.0", "source": "git+https://example.invalid", "checksum": "a" * 64}]
        self.assertFalse(module.lock_matches({"katana-render-contract": row}, packages)["katana-render-contract"])

    def test_run_rejects_wrong_saved_run_identity(self) -> None:
        with patch.object(module, "fetch", return_value={"id": 7, "head_sha": "b" * 40}):
            with self.assertRaisesRegex(ValueError, "identity mismatch"):
                module.run_proof("owner/repo", 8, "b" * 40, ".github/workflows/ci.yml", "push")

    def test_run_rejects_non_success_publication(self) -> None:
        with patch.object(module, "fetch", return_value={"id": 7, "head_sha": "b" * 40, "path": ".github/workflows/ci.yml", "event": "push", "status": "completed", "conclusion": "failure", "repository": {"full_name": "owner/repo"}}):
            with self.assertRaisesRegex(ValueError, "not a successful"):
                module.run_proof("owner/repo", 7, "b" * 40, ".github/workflows/ci.yml", "push")

    def test_run_rejects_non_dispatch_publication(self) -> None:
        with patch.object(module, "fetch", return_value={"id": 7, "head_sha": "b" * 40, "path": module.PUBLISH_WORKFLOW, "event": "push", "status": "completed", "conclusion": "success", "repository": {"full_name": "owner/repo"}}):
            with self.assertRaisesRegex(ValueError, "not a successful"):
                module.run_proof("owner/repo", 7, "b" * 40, module.PUBLISH_WORKFLOW, "workflow_dispatch")


if __name__ == "__main__":
    unittest.main()
