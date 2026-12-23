from __future__ import annotations

from pathlib import Path
import subprocess
import tempfile

import run_parallel_checks as bridge
from local_review_state import ReviewError, strict_json
from run_parallel_cases_fixture import HEAD, ROOT, MoonBridgeFixture


# 登録漏れと意図しない追加を検出するため、実行側の台帳から期待値を作らない。
EXPECTED_AUTHORITY_PATHS = frozenset(
    {
        ".moon/workspace.yml",
        "scripts/quality/receipts/moon.yml",
        "moon.yml",
        "Justfile",
        "package.json",
        "bun.lock",
        "scripts/html/harness-contract-cli.ts",
        "scripts/html/harness-contract-graph.ts",
        "scripts/html/native-coverage-cache-contract.ts",
        "scripts/html/moon-quality-inputs.ts",
        "scripts/html/moon-run-contract.ts",
        "scripts/html/moon-run-schema.ts",
        "scripts/html/moon-run-verification.ts",
        "scripts/html/moon-run-actions.ts",
        "scripts/html/moon-run-native.ts",
        "scripts/html/moon-runtime-bundle.ts",
        "scripts/html/moon-run-repository.ts",
        "scripts/html/moon-run-reports.ts",
        "scripts/html/harness-contract-policy.json",
        "scripts/hooks/run_parallel_checks.py",
        "scripts/hooks/full_check_admission.py",
        "scripts/release/native_coverage_local_aggregate.py",
        "scripts/release/native_coverage_local_anchor.py",
        "scripts/release/native_coverage_local_context.py",
        "scripts/release/native_coverage_local_result.py",
        "scripts/release/native_coverage_preparation.py",
        "scripts/release/native_nextest_producer_state.py",
        "scripts/release/native_nextest_root_coverage.py",
        "scripts/just/rust-quality.just",
        "scripts/release/native_coverage_linux_context.py",
        "scripts/release/native_coverage_result.py",
        "scripts/release/native_coverage_result_cli.py",
        "scripts/mermaid/native-source-manifest.ts",
        "scripts/mermaid/mermaid-pair-manifest.ts",
        "scripts/mermaid/native-build-receipt.ts",
        "scripts/mermaid/native-cli-managed-build.ts",
        "scripts/mermaid/native-cli-managed-build-schema.ts",
        "scripts/mermaid/native-cli-managed-json.ts",
        "scripts/html/moon-authority-inputs.json",
        ".github/workflows/test-and-build.yml",
        "scripts/html/ci-action-sources.ts",
        "scripts/html/graph-moon-ci-leaves.ts",
        ".github/actions/asset-tests/action.yml",
        ".github/actions/automation-contracts/action.yml",
        ".github/actions/automation-source/action.yml",
        ".github/actions/html-owner/action.yml",
        ".github/actions/linux-contracts/action.yml",
        ".github/actions/native-checks/action.yml",
        ".github/actions/native-tools/action.yml",
        ".github/actions/preflight-tools/action.yml",
        ".github/actions/quality-evidence/action.yml",
        ".github/actions/runtime-assets/action.yml",
        ".github/actions/source-quality/action.yml",
        ".github/actions/validation-scope/action.yml",
    }
)


class MoonBridgeTest(MoonBridgeFixture):
    def test_preflight_wrong_authority_and_invalid_envelope_are_rejected(self) -> None:
        wrong = dict(bridge._authority_sha256(ROOT))
        wrong[next(iter(wrong))] = "0" * 64
        result, calls, _request, _ = self.run_isolated(authority_hashes=[wrong])
        self.assertEqual(result, 1)
        self.assertEqual(len(calls), 0)

    def test_current_typescript_preflight_authority_registry_is_consumed_exactly(self) -> None:
        producer_expression = (
            'import { moonRunContract } from "./scripts/html/harness-contract-cli.ts"; '
            'console.log(JSON.stringify({schema: 1, staticContractOnly: true, '
            'errors: [], moonRunContract: moonRunContract(process.cwd())}));'
        )
        preflight = subprocess.run(
            ["bun", "-e", producer_expression],
            check=False,
            cwd=ROOT,
            capture_output=True,
            text=True,
        )
        self.assertEqual(preflight.returncode, 0, preflight.stderr)
        envelope = strict_json(preflight.stdout)
        self.assertEqual(
            set(envelope["moonRunContract"]["inputSha256"]), EXPECTED_AUTHORITY_PATHS
        )
        self.assertEqual(envelope["moonRunContract"]["inputSha256"], bridge._authority_sha256(ROOT))
        result, calls, request, _ = self.run_isolated(preflight_text=preflight.stdout)
        self.assertEqual(result, 0)
        self.assertEqual(len(calls), 2)
        self.assertIsNotNone(request)

    def test_authority_registry_rejects_duplicate_empty_and_unsafe_inputs(self) -> None:
        invalid_registries = [
            '{"schema":1,"inputs":{"scripts/html/moon-authority-inputs.json":true,"scripts/html/moon-authority-inputs.json":true}}',
            '{"schema":1,"inputs":{}}',
            '{"schema":1,"inputs":{"../outside":true}}',
        ]
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            registry = root / bridge.AUTHORITY_REGISTRY_PATH
            registry.parent.mkdir(parents=True)
            for raw in invalid_registries:
                registry.write_text(raw, encoding="utf-8")
                with self.subTest(raw=raw), self.assertRaises(ReviewError):
                    bridge._authority_paths(root)

    def test_authority_or_head_change_during_moon_or_verification_is_rejected(self) -> None:
        current = bridge._authority_sha256(ROOT)
        changed = dict(current)
        changed[next(iter(current))] = "0" * 64
        result, calls, request, _ = self.run_isolated(authority_hashes=[current, changed])
        self.assertEqual(result, 1)
        self.assertEqual(len(calls), 1)
        self.assertIsNone(request)

        result, calls, request, _ = self.run_isolated(
            authority_hashes=[current, current, current, changed]
        )
        self.assertEqual(result, 1)
        self.assertEqual(len(calls), 2)
        self.assertIsNotNone(request)

        result, calls, request, _ = self.run_isolated(head_values=[HEAD, "b" * 40])
        self.assertEqual(result, 1)
        self.assertEqual(len(calls), 1)
        self.assertIsNone(request)
