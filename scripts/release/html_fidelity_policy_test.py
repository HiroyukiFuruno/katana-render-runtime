from __future__ import annotations
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

SPEC = importlib.util.spec_from_file_location("html_fidelity_policy", Path(__file__).with_name("html_fidelity_policy.py"))
assert SPEC and SPEC.loader
POLICY = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(POLICY)


class HtmlPolicyTests(unittest.TestCase):
    def test_issue134_work_branch_and_final_release_branch_select_release95(self) -> None:
        for ref in ("release/html-fidelity-106", "refs/heads/release/html-fidelity-106"):
            value = POLICY.select_html_policy("0.4.24", ref)
            self.assertEqual((value["phase"], value["threshold"]), ("release95", 95))
            self.assertTrue(str(value["authorization"]).endswith("/issues/134"))
        for ref in ("release/v0.4.25", "refs/heads/release/v0.4.25"):
            value = POLICY.select_html_policy("0.4.25", ref)
            self.assertEqual((value["phase"], value["threshold"]), ("release95", 95))
        for version, ref in (("0.4.23", "master"), ("0.4.25", "master"), ("0.4.25", "release/other"), ("0.4.24", "feature/v0.4.24")):
            value = POLICY.select_html_policy(version, ref)
            self.assertEqual((value["phase"], value["threshold"]), ("final", 99))

    def test_issue138_selects_release95_only_on_its_versioned_release_branch(self) -> None:
        for ref in ("release/v0.4.26", "refs/heads/release/v0.4.26"):
            with self.subTest(ref=ref):
                value = POLICY.select_html_policy("0.4.26", ref)
                self.assertEqual((value["phase"], value["threshold"]), ("release95", 95))
                self.assertTrue(value["authorization"].endswith("/issues/138"))
                self.assertEqual(POLICY.fidelity_recipe_for_phase(value["phase"]), "html-fidelity-release95-check")
                with self.assertRaisesRegex(ValueError, "version differ"):
                    POLICY.select_html_policy("0.4.25", ref)
        for ref in ("refs/tags/v0.4.26", "master", "release/html-fidelity-106", "release/verify", "release/other"):
            with self.subTest(ref=ref):
                value = POLICY.select_html_policy("0.4.26", ref)
                self.assertEqual((value["phase"], value["threshold"], value["authorization"]), ("final", 99, None))

    def test_issue149_applies_only_to_the_integration_release_pull_request(self) -> None:
        for ref in ("release/v0.4.27", "refs/heads/release/v0.4.27"):
            with self.subTest(ref=ref):
                value = POLICY.select_html_policy("0.4.27", ref)
                self.assertEqual((value["phase"], value["threshold"]), ("release95", 95))
                self.assertEqual(value["authorization"], "https://github.com/HiroyukiFuruno/katana-render-runtime/issues/149")
                with self.assertRaisesRegex(ValueError, "version differ"):
                    POLICY.select_html_policy("0.4.26", ref)
        for version, ref in (("0.4.27", "master"), ("0.4.27", "refs/tags/v0.4.27"), ("0.4.28", "release/v0.4.28")):
            with self.subTest(version=version, ref=ref):
                value = POLICY.select_html_policy(version, ref)
                self.assertEqual((value["phase"], value["threshold"], value["authorization"]), ("final", 99, None))

    def test_historical_interim90_selection_is_preserved_for_the_published_release(self) -> None:
        for ref in ("release/v0.4.24", "refs/heads/release/v0.4.24", "master", "refs/heads/master", "refs/tags/v0.4.24"):
            value = POLICY.select_html_policy("0.4.24", ref)
            self.assertEqual((value["phase"], value["threshold"]), ("interim", 90))
            self.assertTrue(str(value["authorization"]).endswith("/issues/109"))

    def test_recipe_dispatch_preserves_all_three_immutable_phases(self) -> None:
        expected = {
            "final": "html-fidelity-check",
            "interim": "html-fidelity-interim-check",
            "release95": "html-fidelity-release95-check",
        }
        for phase, recipe in expected.items():
            self.assertEqual(POLICY.fidelity_recipe_for_phase(phase), recipe)
        with self.assertRaisesRegex(ValueError, "unsupported HTML fidelity recipe phase"):
            POLICY.fidelity_recipe_for_phase("unknown")

    def test_evidence_policy_version_does_not_parse_the_authorized_nonversion_branch(self) -> None:
        self.assertEqual(POLICY.evidence_policy_version("release/v0.4.25"), "0.4.25")
        self.assertEqual(
            POLICY.evidence_policy_version("release/html-fidelity-106"),
            POLICY.workspace_version(),
        )

    def test_release95_does_not_apply_to_its_tag_or_wrong_version(self) -> None:
        value = POLICY.select_html_policy("0.4.25", "refs/tags/v0.4.25")
        self.assertEqual((value["phase"], value["threshold"]), ("final", 99))
        with self.assertRaisesRegex(ValueError, "version differ"):
            POLICY.select_html_policy("0.4.24", "release/v0.4.25")

    def test_issue134_release95_target_is_accepted_by_the_publication_branch_contract(self) -> None:
        workflow = (POLICY.ROOT / ".github/workflows/release.yml").read_text()
        self.assertIn("startsWith(github.event.pull_request.head.ref, 'release/v')", workflow)
        selection = POLICY.select_html_policy("0.4.25", "release/v0.4.25")
        self.assertEqual((selection["phase"], selection["threshold"]), ("release95", 95))

    def test_mismatched_release_version_is_rejected(self) -> None:
        for ref in ("release/v0.4.24", "refs/tags/v0.4.24"):
            with self.assertRaisesRegex(ValueError, "version differ"):
                POLICY.select_html_policy("0.4.23", ref)

    def test_manual_verification_refs_select_final(self) -> None:
        for ref in ("release/verify", "refs/heads/release/verify"):
            with self.subTest(ref=ref):
                value = POLICY.select_html_policy("0.4.24", ref)
                self.assertEqual((value["phase"], value["threshold"]), ("final", 99))
                self.assertIsNone(value["authorization"])

    def test_policy_threshold_version_and_authorization_cannot_be_overridden(self) -> None:
        original = json.loads((POLICY.ROOT / POLICY.POLICY_PATH).read_text())
        for section, field, value in (
            ("release95", "threshold", 94),
            ("release95", "version", "0.4.26"),
            ("release95", "authorization", "https://example.com/134"),
            ("release95Continuations", "0.4.26", "https://example.com/138"),
            ("release95Continuations", "0.4.27", original["release95Continuations"]["0.4.26"]),
        ):
            with tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                target = root / POLICY.POLICY_PATH
                target.parent.mkdir(parents=True)
                mutated = json.loads(json.dumps(original))
                mutated[section][field] = value
                target.write_text(json.dumps(mutated))
                with self.assertRaisesRegex(ValueError, "unauthorized"):
                    POLICY.select_html_policy("9.8.7", "release/html-fidelity-106", root)

    def test_source_covers_every_imported_recipe_file(self) -> None:
        lines = (POLICY.ROOT / "Justfile").read_text().splitlines()
        imports = {Path(line.split("'")[1]) for line in lines if line.startswith("import ")}
        self.assertEqual(imports, {p for p in POLICY.SOURCE_PATHS if p.suffix == ".just"})

    def test_source_digest_changes_when_current_contract_changes(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for name in POLICY.SOURCE_PATHS:
                target = root / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes((POLICY.ROOT / name).read_bytes())
            before = POLICY.select_html_policy("9.8.7", "release/html-fidelity-106", root)
            (root / "scripts/html/fidelity-phase.ts").write_text("changed source")
            after = POLICY.select_html_policy("9.8.7", "release/html-fidelity-106", root)
            self.assertNotEqual(before["source_sha256"], after["source_sha256"])


if __name__ == "__main__":
    unittest.main()
