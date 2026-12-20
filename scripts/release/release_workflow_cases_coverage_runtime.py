from __future__ import annotations

import os
import json
import shlex
import subprocess
from pathlib import Path
from release_workflow_cases_base import ReleaseWorkflowContractBase


class ReleaseWorkflowCoverageRuntimeTest(ReleaseWorkflowContractBase):
    def test_coverage_delegates_root_collection_without_wiping_build_cache(
        self,
    ) -> None:
        root = Path(__file__).parents[2]
        dumped = subprocess.run(
            ["just", "--dump", "--dump-format", "json"],
            cwd=root,
            capture_output=True,
            text=True,
            check=True,
        )
        document: object = json.loads(dumped.stdout)
        assert isinstance(document, dict)
        recipes: object = document.get("recipes")
        assert isinstance(recipes, dict)
        wrapper: object = recipes.get("coverage")
        assert isinstance(wrapper, dict)
        self.assertEqual(
            wrapper.get("body"),
            [
                ["just performance-harness-coverage"],
                ["just root-test-and-coverage"],
                ["just coverage-result-check"],
            ],
        )
        expanded = subprocess.run(
            ["just", "--dry-run", "root-test-and-coverage"],
            cwd=root,
            env={**os.environ, "CARGO": "cargo", "TEST_THREADS": "2"},
            capture_output=True,
            text=True,
            check=True,
        )
        recipe_commands = (expanded.stdout + expanded.stderr).splitlines()
        parsed_commands = [shlex.split(command) for command in recipe_commands]
        delegated = [
            tokens for tokens in parsed_commands
            if "scripts/release/native_nextest_root_coverage.py" in tokens
        ]
        self.assertEqual(len(delegated), 1)
        producer = delegated[0]
        script_index = producer.index("scripts/release/native_nextest_root_coverage.py")
        self.assertEqual(producer[script_index + 1:], ["--repo", str(root)])
        self.assertIn("CARGO=cargo", producer[:script_index])
        self.assertIn("TEST_THREADS=2", producer[:script_index])
        self.assertFalse(any("llvm-cov" in tokens for tokens in parsed_commands))

        aggregate = subprocess.run(
            ["just", "--dry-run", "coverage-result-check"],
            cwd=root,
            capture_output=True,
            text=True,
            check=True,
        )
        aggregate_commands = [
            shlex.split(command)
            for command in (aggregate.stdout + aggregate.stderr).splitlines()
            if command.strip()
        ]
        self.assertEqual(
            aggregate_commands,
            [
                [
                    "python3",
                    "scripts/release/native_coverage_local_aggregate.py",
                    "--repo",
                    str(root),
                ]
            ],
        )
        aggregate_source = (
            root / "scripts/release/native_coverage_local_aggregate.py"
        ).read_text(encoding="utf-8")
        self.assertIn('failure == "coverage-policy"', aggregate_source)
        self.assertIn('valid": valid', aggregate_source)

        for tokens in parsed_commands:
            if tokens and tokens[0] == "rm":
                self.assertFalse(
                    any(
                        argument == "target"
                        or argument.startswith(("target/", "./target/"))
                        for argument in tokens[1:]
                    ),
                    "coverage must retain Cargo build caches",
                )
            if len(tokens) > 1 and tokens[1] == "clean":
                self.assertIn("llvm-cov", tokens)

    def test_check_dry_run_uses_two_threads_by_default_and_preserves_override(
        self,
    ) -> None:
        root = Path(__file__).parents[2]
        cases: tuple[tuple[str | None, str], ...] = (
            (None, "2"),
            ("1", "1"),
            ("3", "3"),
        )
        for supplied, expected in cases:
            with self.subTest(supplied=supplied):
                environment = os.environ.copy()
                if supplied is None:
                    environment.pop("TEST_THREADS", None)
                else:
                    environment["TEST_THREADS"] = supplied
                completed = subprocess.run(
                    ["just", "--dry-run", "check"],
                    cwd=root,
                    env=environment,
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertEqual(completed.returncode, 0, completed.stderr)
                output = completed.stdout + completed.stderr
                self.assertIn(f"TEST_THREADS='{expected}'", output)

    def test_native_nextest_diagnostic_supports_scoped_filter_and_prerequisites(
        self,
    ) -> None:
        root = Path(__file__).parents[2]
        filter_cases: tuple[tuple[str, tuple[str, ...]], ...] = (
            ("", ("--test-threads=2",)),
            ("class diagram [ja]", ("--test-threads=2", "-E", "class diagram [ja]")),
        )
        job_cases: tuple[tuple[str | None, str], ...] = ((None, "2"), ("3", "3"))
        for filter_value, expected_suffix in filter_cases:
            for supplied_jobs, expected_jobs in job_cases:
                with self.subTest(filter=filter_value, jobs=supplied_jobs):
                    environment = os.environ.copy()
                    if supplied_jobs is None:
                        environment.pop("JOBS", None)
                    else:
                        environment["JOBS"] = supplied_jobs
                    environment["TEST_THREADS"] = "2"
                    completed = subprocess.run(
                        ["just", "--dry-run", "native-nextest-diagnostic", filter_value],
                        cwd=root,
                        env=environment,
                        capture_output=True,
                        text=True,
                        check=True,
                    )
                    commands = [
                        shlex.split(line)
                        for line in (completed.stdout + completed.stderr).splitlines()
                        if "llvm-cov" in line and "nextest" in line
                    ]
                    self.assertEqual(len(commands), 1)
                    command = commands[0]
                    self.assertIn(f"CARGO_BUILD_JOBS={expected_jobs}", command)
                    self.assertIn("--workspace", command)
                    self.assertIn("--all-targets", command)
                    self.assertIn("--all-features", command)
                    self.assertIn("--no-report", command)
                    for token in expected_suffix:
                        self.assertIn(token, command)
                    if filter_value:
                        self.assertLess(command.index("-E"), len(command) - 1)
                        self.assertEqual(command[command.index("-E") + 1], filter_value)
                    else:
                        self.assertNotIn("-E", command)
                    rendered = completed.stdout + completed.stderr
                    self.assertIn("plantuml-lgpl", rendered)
                    self.assertIn("bun run runtime-bundle:check", rendered)
