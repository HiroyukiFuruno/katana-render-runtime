from __future__ import annotations

import json
import os
import shutil
import tempfile
import unittest
import local_review
import local_review_state
from argparse import Namespace
from pathlib import Path
from unittest.mock import patch
from typing import Any, cast
from local_review_contract import receipt_payload, validate_receipt
from local_review_state import ReviewError, command, digest
from local_review_cases_support import TEST_REVIEWED_HEAD_SHA, inputs, review


class JustOverridesTest(unittest.TestCase):
    def test_actual_just_overrides_reach_explicit_local_review_and_quality_runner(self) -> None:
        repository = Path(__file__).resolve().parents[2]
        names = ("COVERAGE_MIN_LINES", "COVERAGE_MAX_UNCOVERED_LINES", "TEST_THREADS",
                 "RUSTFLAGS", "CARGO", "JOBS", "CHECK_JOBS")
        with tempfile.TemporaryDirectory() as temporary, patch.dict(os.environ, {"PATH": os.environ["PATH"], "CI": "true"}, clear=True):
            root = Path(temporary).resolve()
            (root / "Justfile").write_text((repository / "Justfile").read_text())
            shutil.copytree(repository / "scripts" / "just", root / "scripts" / "just")
            (root / "Cargo.toml").write_text('[package]\nversion = "0.4.22"\n')
            hooks = root / "scripts" / "hooks"
            hooks.mkdir(parents=True)
            for dependency in ("local_review_state.py", "release_self_review_gate.py"):
                shutil.copyfile(repository / "scripts/hooks" / dependency, hooks / dependency)
            cache_script = root / "scripts" / "plantuml" / "cache-dir.sh"
            cache_script.parent.mkdir()
            cache_script.write_text((repository / "scripts/plantuml/cache-dir.sh").read_text())
            common = f"import json,sys\nfrom pathlib import Path\nsys.path.insert(0, {str(repository / 'scripts/hooks')!r})\nfrom local_review_state import gate_configuration\n"
            (hooks / "local_review.py").write_text(
                common + "Path('review.json').write_text(json.dumps(gate_configuration(Path.cwd())))\n"
                + "Path('review-invocations.log').open('a').write('invoked\\n')\n"
            )
            (hooks / "run_parallel_checks.py").write_text(common + "Path('runner.json').write_text(json.dumps({'config':gate_configuration(Path.cwd()),'jobs':sys.argv[-1]}))\n")
            def run_local_review(overrides: list[str]) -> dict[str, Any]:
                command(["just", "--justfile", str(root / "Justfile"), *overrides, "local-review"], root)
                return cast(dict[str, Any], json.loads((root / "review.json").read_text()))
            def run_quality_check(overrides: list[str]) -> dict[str, Any]:
                invocation_count = len((root / "review-invocations.log").read_text().splitlines())
                command(["just", "--justfile", str(root / "Justfile"), *overrides, "check"], root)
                self.assertEqual(len((root / "review-invocations.log").read_text().splitlines()), invocation_count)
                executed = json.loads((root / "runner.json").read_text())
                self.assertEqual(executed["config"]["CHECK_JOBS"], executed["jobs"])
                return cast(dict[str, Any], executed["config"])
            baseline = run_local_review([])
            self.assertEqual(baseline["TEST_THREADS"], "2")
            self.assertEqual(baseline, run_quality_check([]))
            self.assertEqual(baseline, local_review_state.gate_configuration(root))
            explicit_values = {**baseline, "TEST_THREADS": "3"}
            explicit = [argument for name in names if name != "RUSTFLAGS"
                        for argument in ("--set", name, explicit_values[name])]
            explicit.append(f"RUSTFLAGS={explicit_values['RUSTFLAGS']}")
            self.assertEqual(explicit_values, run_local_review(explicit))
            self.assertEqual(explicit_values, run_quality_check(explicit))
            for name, changed in [("CHECK_JOBS", "1"), ("TEST_THREADS", "3"), ("CARGO", "cargo --offline"),
                                  ("JOBS", "4"), ("RUSTFLAGS", "-D warnings -C opt-level=1"),
                                  ("COVERAGE_MIN_LINES", "100.0"), ("COVERAGE_MAX_UNCOVERED_LINES", "00")]:
                with self.subTest(name=name):
                    override = [f"RUSTFLAGS={changed}"] if name == "RUSTFLAGS" else ["--set", name, changed]
                    review_value = run_local_review(override)
                    quality_value = run_quality_check(override)
                    self.assertEqual(review_value, quality_value)
                    self.assertEqual(review_value[name], changed)
                    self.assertNotEqual(digest(baseline), digest(review_value))

    def test_effective_gate_settings_invalidate_receipt_and_defaults_reuse(self) -> None:
        root = Path(__file__).resolve().parents[2]
        args = Namespace(base="origin/master", requirements=None)
        with patch.object(local_review, "source_snapshot", return_value=inputs()["source"]), patch.object(local_review, "issue_context", return_value=inputs()["issues"]):
            with patch.dict(os.environ, {"PATH": os.environ["PATH"], "CI": "true"}, clear=True):
                baseline = local_review.build_inputs(root, args, [89])
            for name, changed in [("COVERAGE_MIN_LINES", "95"), ("COVERAGE_MAX_UNCOVERED_LINES", "2"),
                                  ("TEST_THREADS", "8"), ("RUSTFLAGS", ""), ("CARGO", "cargo --offline"),
                                  ("CARGO_BUILD_TARGET", "aarch64-apple-darwin")]:
                with self.subTest(name=name), patch.dict(os.environ, {"PATH": os.environ["PATH"], "CI": "true", name: changed}, clear=True):
                    updated = local_review.build_inputs(root, args, [89])
                    self.assertNotEqual(baseline, updated)
                    with self.assertRaisesRegex(ReviewError, "another input"):
                        validate_receipt(receipt_payload(baseline, review(baseline), TEST_REVIEWED_HEAD_SHA), updated)
            defaults = {"PATH": os.environ["PATH"], "CI": "true", "COVERAGE_MIN_LINES": "100",
                        "COVERAGE_MAX_UNCOVERED_LINES": "0", "TEST_THREADS": "2", "RUSTFLAGS": "-D warnings",
                        "GITHUB_TOKEN": "secret-not-an-input"}
            with patch.dict(os.environ, defaults, clear=True):
                self.assertEqual(baseline, local_review.build_inputs(root, args, [89]))
            self.assertNotIn("GITHUB_TOKEN", json.dumps(baseline))

    def test_codex_is_read_only_high_and_separate_from_quality_lanes(self) -> None:
        arguments = local_review.review_command(Path.cwd(), Path("result.json"))
        self.assertIn("read-only", arguments)
        self.assertIn("gpt-6.1-sol", arguments)
        self.assertIn('model_reasoning_effort="high"', arguments)
        self.assertNotIn("--worktree", arguments)
        root = Path(__file__).resolve().parents[2]
        justfile = (root / "Justfile").read_text()
        section = justfile.split("\ncheck:\n", 1)[1].split("\n\n", 1)[0]
        self.assertNotIn("scripts/hooks/local_review.py", section)
        self.assertLess(
            section.index("release_self_review_gate.py"),
            section.index("run_parallel_checks.py"),
        )
        local_review_section = justfile.split("\nlocal-review:\n", 1)[1].split("\n\n", 1)[0]
        self.assertIn("scripts/hooks/local_review.py", local_review_section)
