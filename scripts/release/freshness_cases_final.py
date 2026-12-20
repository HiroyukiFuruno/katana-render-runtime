from freshness_svg_case import CasesMixin
from pathlib import Path
from freshness_test_support import freshness
import hashlib
import json
from unittest.mock import patch
import subprocess


class FinalCases(CasesMixin):
    def test_stale_javascript_lock_rejects_release(self) -> None:
        result, _, stderr = self.run_check(self.clean_responses(), javascript_fresh=False)
        self.assertEqual(result, 1)
        self.assertIn("JavaScript bun.lock is not at the latest compatible resolution", stderr)

    def test_transitive_javascript_dependency_is_accepted_when_bun_resolution_is_fresh(self) -> None:
        (self.root / "bun.lock").write_text(
            json.dumps({"packages": {"example": ["example@1.0.0", "", {}], "transitive": ["transitive@1.0.0", "", {}]}}),
            encoding="utf-8",
        )
        result, _, stderr = self.run_check(self.clean_responses())
        self.assertEqual(result, 0, stderr)

    def test_bun_lock_dependency_path_uses_the_resolved_package_name(self) -> None:
        (self.root / "bun.lock").write_text(
            json.dumps({"packages": {"parent/commander": ["commander@1.0.0", "", {}]}}),
            encoding="utf-8",
        )
        responses = self.clean_responses()
        responses["https://registry.npmjs.org/commander/latest"] = {"version": "1.0.0"}
        result, _, stderr = self.run_check(responses)
        self.assertEqual(result, 0, stderr)

    def test_stale_javascript_prerelease_lock_rejects_release(self) -> None:
        result, _, stderr = self.run_check(self.clean_responses(), javascript_fresh=False)
        self.assertEqual(result, 1)
        self.assertIn("JavaScript bun.lock is not at the latest compatible resolution", stderr)

    def test_stale_runtime_asset_rejects_release(self) -> None:
        responses = self.clean_responses()
        responses["https://example.test/runtime"] = {"version": "1.2.0"}
        result, _, stderr = self.run_check(responses)
        self.assertEqual(result, 1)
        self.assertIn("Runtime asset mermaid: 1.0.0 -> 1.2.0", stderr)

    def test_runtime_asset_catalog_properties_are_order_independent(self) -> None:
        (self.root / "scripts/runtime-assets/runtime-asset-common.ts").write_text(
            self.runtime_catalog_source(reverse_properties=True),
            encoding="utf-8",
        )
        result, _, stderr = self.run_check(self.clean_responses())
        self.assertEqual(result, 0, stderr)

    def test_runtime_asset_patched_upstream_uses_upstream_version(self) -> None:
        (self.root / "scripts/runtime-assets/runtime-asset-common.ts").write_text(
            self.runtime_catalog_source(
                "12.2.0-krr.pr6823.1",
                'source: { kind: "patched-upstream", upstreamVersion: "12.2.0", immutableUrl: "https://example.test/patched", provenancePath: "scripts/runtime-assets/mermaid.provenance.json" }',
            ),
            encoding="utf-8",
        )
        packages = freshness.runtime_assets(self.root)
        self.assertEqual(len(packages), 1)
        self.assertEqual(packages[0].current, "12.2.0")
        self.assertEqual(packages[0].name, "mermaid|https://example.test/runtime")

    def test_mermaid_sankey_hold_requires_verified_package_and_reviewed_upstream(self) -> None:
        catalog = self.root / "scripts/runtime-assets/runtime-asset-common.ts"
        catalog.write_text(
            self.runtime_catalog_source(
                "12.3.0-krr.pr6823.1",
                'source: { kind: "patched-upstream", upstreamVersion: "12.3.0", immutableUrl: "https://example.test/patched", provenancePath: "scripts/runtime-assets/mermaid.provenance.json" }',
            ).replace("https://example.test/runtime", "https://registry.npmjs.org/mermaid/latest"),
            encoding="utf-8",
        )
        path = Path("vendor/mermaid.min.js")
        retained = self.root / path
        retained.parent.mkdir()
        retained.write_bytes(b"verified bundle")
        digest = hashlib.sha256(retained.read_bytes()).hexdigest()
        with patch.object(freshness, "MERMAID_SANKEY_PATCH_INPUTS", {path: digest}):
            package, = freshness.runtime_assets(self.root)
            self.assertFalse(freshness.is_stale(package, "12.4.1"))
            self.assertTrue(freshness.is_stale(package, "12.4.2"))
            retained.write_bytes(b"changed bundle")
            changed, = freshness.runtime_assets(self.root)
            self.assertTrue(freshness.is_stale(changed, "12.4.1"))

    def test_runtime_asset_catalog_is_parsed_without_execution(self) -> None:
        catalog = self.root / "scripts/runtime-assets/runtime-asset-common.ts"
        catalog.write_text(
            self.runtime_catalog_source() + 'throw new Error("catalog source must not execute");\n',
            encoding="utf-8",
        )
        packages = freshness.runtime_assets(self.root)
        self.assertEqual([package.current for package in packages], ["1.0.0"])

    def test_runtime_asset_cli_boundary_rejects_invalid_json_payloads(self) -> None:
        invalid_outputs = (
            "not json",
            "{}",
            "[]",
            '[{"kind":"mermaid","kind":"drawio","version":"1.0.0","latestUrl":"https://example.test/runtime"}]',
            '[{"kind":"mermaid","version":"1.0.0","latestUrl":"https://example.test/runtime","extra":true}]',
            '[{"kind":"mermaid","version":"1.0.0"}]',
            '[{"kind":"mermaid","version":"1.0.0","latestUrl":" "}]',
            '[{"kind":"mermaid","version":1,"latestUrl":"https://example.test/runtime"}]',
            '[{"kind":"mermaid","version":"1.0.0","latestUrl":"https://example.test/runtime"},{"kind":"mermaid","version":"1.0.0","latestUrl":"https://example.test/runtime"}]',
        )
        for output in invalid_outputs:
            with self.subTest(output=output):
                completed = subprocess.CompletedProcess([], 0, output, "")
                with patch.object(freshness.subprocess, "run", return_value=completed):
                    with self.assertRaises(ValueError):
                        freshness.runtime_assets(self.root)

    def test_runtime_asset_cli_failure_is_not_hidden(self) -> None:
        completed = subprocess.CompletedProcess([], 7, "", "AST parsing failed")
        with patch.object(freshness.subprocess, "run", return_value=completed) as run:
            with self.assertRaisesRegex(ValueError, "exited with 7: AST parsing failed"):
                freshness.runtime_assets(self.root)
        arguments = run.call_args.args[0]
        self.assertEqual(arguments[0:2], ["bun", "run"])
        self.assertEqual(Path(arguments[2]), freshness.RUNTIME_CATALOG_CLI.resolve())
        self.assertEqual(arguments[3:], ["--freshness-catalog", str((self.root / freshness.RUNTIME_CATALOG).resolve())])
        self.assertEqual(run.call_args.kwargs["cwd"], freshness.RUNTIME_CATALOG_CLI.resolve().parents[2])

    def test_runtime_asset_cli_start_failure_is_fail_closed(self) -> None:
        with patch.object(freshness.subprocess, "run", side_effect=OSError("bun unavailable")):
            with self.assertRaisesRegex(ValueError, "AST CLI failed to start"):
                freshness.runtime_assets(self.root)

    def test_runtime_asset_cli_timeout_fails_closed(self) -> None:
        with patch.object(
            freshness.subprocess,
            "run",
            side_effect=subprocess.TimeoutExpired(["bun", "run"], timeout=120),
        ):
            result, _, stderr = self.run_check(self.clean_responses())
        self.assertEqual(result, 1)
        self.assertIn("failed closed", stderr)
        self.assertIn("timed out", stderr)
        self.assertNotIn("Traceback", stderr)

    def test_transport_failure_is_fail_closed(self) -> None:
        responses = self.clean_responses()
        responses["https://example.test/runtime"] = ValueError("request failed for https://example.test/runtime: timeout")
        result, _, stderr = self.run_check(responses)
        self.assertEqual(result, 1)
        self.assertIn("failed closed", stderr)
        self.assertIn("timeout", stderr)

    def test_invalid_latest_version_is_fail_closed(self) -> None:
        responses = self.clean_responses()
        responses["https://example.test/runtime"] = {"version": "newest"}
        result, _, stderr = self.run_check(responses)
        self.assertEqual(result, 1)
        self.assertIn("failed closed", stderr)
        self.assertIn("unsupported semantic version", stderr)

    def test_non_object_latest_response_is_fail_closed_without_traceback(self) -> None:
        responses = self.clean_responses()
        responses["https://example.test/runtime"] = ["2.0.0"]
        result, _, stderr = self.run_check(responses)
        self.assertEqual(result, 1)
        self.assertIn("failed closed", stderr)
        self.assertIn("latest version response must be a JSON object", stderr)
        self.assertNotIn("Traceback", stderr)
