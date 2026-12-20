"""Local preparation precedes collection but cannot repair evidence during validation."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock
from unittest.mock import patch

import native_coverage_local_result as local_result
import native_coverage_preparation as preparation
import native_coverage_result_cli as result_cli
import native_nextest_producer_state as producer_state
import native_nextest_root_coverage as root_coverage


REPO = Path(__file__).resolve().parents[2]


class NativeCoveragePreparationTests(unittest.TestCase):
    def test_preparation_is_macos_only_and_uses_the_common_recipe(self) -> None:
        with patch.object(sys, "platform", "linux"), patch.object(subprocess, "run") as run:
            preparation.prepare_cargo_inputs(REPO)
        run.assert_not_called()

        with patch.object(sys, "platform", "darwin"), patch.object(subprocess, "run") as run:
            run.return_value = subprocess.CompletedProcess([], 0)
            preparation.prepare_cargo_inputs(REPO)
        run.assert_called_once_with(
            ["just", "native-coverage-cargo-inputs"], cwd=REPO, stdout=sys.stderr, check=False,
        )

    def test_foreign_justfile_is_not_executed(self) -> None:
        with patch.object(sys, "platform", "darwin"), patch.object(subprocess, "run") as run:
            with self.assertRaisesRegex(local_result.LocalCoverageError, "physical"):
                preparation.prepare_cargo_inputs(REPO.parent)
        run.assert_not_called()

    def test_preparation_failure_is_not_hidden(self) -> None:
        with patch.object(sys, "platform", "darwin"), patch.object(subprocess, "run") as run:
            run.return_value = subprocess.CompletedProcess([], 1)
            with self.assertRaisesRegex(local_result.LocalCoverageError, "locked Cargo"):
                preparation.prepare_cargo_inputs(REPO)
        run.assert_called_once()

    def test_cli_prepares_only_before_identity_sampling(self) -> None:
        for command, extra, required in (
            ("local-key", ["--moon-fingerprint"], True),
            ("local-begin", [], True),
            ("local-diagnose", [], False),
            ("local-collect-finish", ["--producer-exit", "0"], False),
            ("local-finish", ["--producer-exit", "0"], False),
            ("local-collection-validate", [], False),
            ("local-validate", [], False),
        ):
            with (
                self.subTest(command=command),
                patch.object(preparation, "prepare_cargo_inputs") as prepare,
                patch.object(result_cli, "_run") as run,
            ):
                def dispatch(_: object, ready: bool = required, stage: Mock = prepare) -> dict[str, object]:
                    if ready:
                        stage.assert_called_once_with(REPO)
                    else:
                        stage.assert_not_called()
                    return {"ok": True}

                run.side_effect = dispatch
                code = result_cli.main(["--repo", str(REPO), command, "--producer", "performance", *extra])
                self.assertEqual(code, 0)
                run.assert_called_once()
                self.assertEqual(prepare.call_count, int(required))

    def test_cli_preparation_failure_stops_before_begin(self) -> None:
        with (
            patch.object(preparation, "prepare_cargo_inputs", side_effect=local_result.LocalCoverageError("failed")),
            patch.object(result_cli, "_run") as run,
        ):
            code = result_cli.main(["--repo", str(REPO), "local-begin", "--producer", "root"])
        self.assertEqual(code, 1)
        run.assert_not_called()

    def test_root_coverage_prepares_inside_lock_before_begin(self) -> None:
        events: list[str] = []

        @contextmanager
        def lock(_: Path) -> Iterator[None]:
            events.append("lock")
            try:
                yield
            finally:
                events.append("unlock")

        with (
            patch.object(local_result, "_ensure_report_directory"),
            patch.object(producer_state, "_root_lock", side_effect=lock),
            patch.object(preparation, "prepare_cargo_inputs", side_effect=lambda _: events.append("prepare")),
            patch.object(root_coverage, "_begin", side_effect=RuntimeError("begin")) as begin,
        ):
            with self.assertRaisesRegex(RuntimeError, "begin"):
                root_coverage.run_root(REPO)
            begin.assert_called_once_with(REPO)
        self.assertEqual(events, ["lock", "prepare", "unlock"])

    def test_root_preparation_failure_stops_before_begin(self) -> None:
        with (
            patch.object(local_result, "_ensure_report_directory"),
            patch.object(producer_state, "_root_lock"),
            patch.object(preparation, "prepare_cargo_inputs", side_effect=local_result.LocalCoverageError("failed")),
            patch.object(root_coverage, "_begin") as begin,
        ):
            with self.assertRaises(local_result.LocalCoverageError):
                root_coverage.run_root(REPO)
        begin.assert_not_called()

    @unittest.skipIf(sys.platform == "win32", "POSIX flock is unavailable on Windows")
    def test_coverage_guards_prevent_sweeps_and_release_on_error(self) -> None:
        import fcntl

        with patch.object(sys, "path", [str(REPO / "scripts/hooks"), *sys.path]):
            import run_locked_command as runner

        with tempfile.TemporaryDirectory() as temporary:
            home = Path(temporary)
            producer = home / "producer.lock"
            registry = home / ".cargo/.package-cache-mutate"

            def reject_sweep(*_: object) -> int:
                with registry.open("r+b") as exclusive:
                    with self.assertRaises(BlockingIOError):
                        fcntl.flock(exclusive, fcntl.LOCK_EX | fcntl.LOCK_NB)
                raise RuntimeError("body failure")

            for mode in ("root", "performance"):
                with (
                    self.subTest(mode=mode),
                    patch.object(Path, "home", return_value=home),
                    patch.dict(os.environ, {"CARGO_HOME": ""}),
                    patch.object(sys, "platform", "darwin"),
                    patch.object(runner, "_run_child", side_effect=reject_sweep),
                ):
                    with self.assertRaisesRegex(RuntimeError, "body failure"):
                        if mode == "root":
                            with producer_state._root_lock(producer):
                                reject_sweep()
                        else:
                            runner.run_locked_command(["--performance-coverage"], root_producer_lock_path=producer)
                    with registry.open("r+b") as released:
                        fcntl.flock(released, fcntl.LOCK_EX | fcntl.LOCK_NB)

    def test_non_macos_collection_does_not_create_local_registry_files(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            home = Path(temporary)
            with patch.object(sys, "platform", "linux"), patch.dict(os.environ, {"CARGO_HOME": temporary}):
                with producer_state._root_lock(home / "producer.lock"):
                    self.assertFalse((home / ".package-cache-mutate").exists())
