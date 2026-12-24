from __future__ import annotations
import json
import os
import subprocess
import sys
import tempfile
import unittest

from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace
from typing import cast
from unittest.mock import patch
import native_cli_build_bindings as bindings
import cargo_capacity_guard_native_cli_observation as guard
import cargo_capacity_guard as capacity_guard
from cargo_capacity_guard import JsonObject


def provide_rtk(test: unittest.TestCase) -> Path:
    directory = Path(test.enterContext(tempfile.TemporaryDirectory())).resolve()
    executable = directory / ("rtk.exe" if os.name == "nt" else "rtk")
    executable.write_text("RTK identity fixture; execution is handled by the unit observer\n")
    executable.chmod(0o700)
    test.enterContext(patch.dict(os.environ, {"PATH": str(directory) + os.pathsep + os.environ["PATH"]}))
    # 呼び出し元の lint 用 target は、独立したビルド環境の入力に含めない。
    os.environ.pop("CARGO_TARGET_DIR", None)
    return executable


class AdmissionFixture(unittest.TestCase):
    def setUp(self) -> None:
        self.rtk = provide_rtk(self)
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name).resolve()
        self.source = self.root / "source.rs"
        self.source.write_text("fn main() {}\n")
        self.records = [guard.file_record(self.source)]
        self.expected: JsonObject = {"schema": "krr-native-build-source-manifest-v1",
            "files": self.records, "digest": guard.source_digest(self.records)}

    def _preflight_fixture(
        self, token: str, report: JsonObject, *, retain_debug: bool = False
    ) -> tuple[Path, Path, SimpleNamespace]:
        attempt = self.root / "tmp" / (token * 64)
        attempt.mkdir(parents=True)
        target = self.root / "target"
        target.mkdir(exist_ok=True)
        if retain_debug:
            (target / "debug").mkdir(parents=True)
        stdout = attempt / "stdout.raw"
        stderr = attempt / "stderr.raw"
        stdout.write_text(json.dumps(report) + "\n")
        stderr.write_text("")
        lifecycle = attempt / "lifecycle.json"
        lifecycle.write_text(json.dumps({"exitCode": 0, "groupClosed": True,
            "rawFdsClosed": True, "raw": [{"path": str(stdout)}, {"path": str(stderr)}]}))
        binding = SimpleNamespace(
            tools={"python3": {"path": sys.executable}},
            child_environment={"PATH": os.environ["PATH"], "CARGO_CAPACITY_PROTECTED_REFS": "[]"},
        )
        return attempt, lifecycle, binding

    def _fresh_capacity_report(self, target: Path, current: int) -> JsonObject:
        return {**guard.policy(target), "metric_available": True, "current_bytes": current,
                "over_capacity": current > cast(int, guard.policy(target)["baseline_bytes"])
                * cast(int, guard.policy(target)["factor"]), "removed": [],
                "cleanup_status": "not-needed"}

    def _cleanup_capacity_report(self, target: Path, current: int, post_clean: int) -> JsonObject:
        policy = guard.policy(target)
        threshold = cast(int, policy["baseline_bytes"]) * cast(int, policy["factor"])
        soft_goal = cast(int, policy["baseline_bytes"])
        shortfall: JsonObject = {"attempt": 1, "maxsize_bytes": soft_goal, "exit_code": 1,
            "output": "insufficient closed inactive artifact capacity; active profiles retained",
            "classification": "closed-inactive-shortfall", "no_mutation": True,
            "staged_paths": [], "invalidated_profiles": [], "pre_clean_bytes": current,
            "post_clean_bytes": current, "actual_removed_bytes": 0, "eviction_details": {},
            "dry_run": False}
        cleanup: JsonObject = {"attempt": 2, "maxsize_bytes": threshold, "exit_code": 0,
            "output": "finite artifact eviction after soft-goal shortfall", "pre_clean_bytes": current,
            "post_clean_bytes": post_clean, "actual_removed_bytes": max(current - post_clean, 0),
            "dry_run": False}
        report: JsonObject = {**policy, "metric_available": True, "current_bytes": current,
            "over_capacity": current > threshold, "removed": ["finite artifact eviction"],
            "cleanup_status": "incomplete", "clean_exitcode": 0,
            "post_clean_bytes": post_clean, "actual_removed_bytes": max(current - post_clean, 0),
            "cleanup_goal_bytes": soft_goal, "cleanup_goal_reached": post_clean <= soft_goal,
            "remaining_over_capacity": post_clean > threshold,
            "cleanup_attempts": [shortfall, cleanup], "finite_cleanup": {},
            "clean_output": "attempt 1: soft-goal shortfall; attempt 2: hard-cap cleanup"}
        self.assertTrue(capacity_guard._safe_incomplete_cleanup_below_hardcap(report))
        return report

    def _sequence_stdout(self, attempt: Path, index: int) -> Path:
        return attempt / f"capacity-sequence-{index}.raw"

    def _measured_sequence(
        self, attempt: Path, sequence: list[tuple[JsonObject, int, str]]
    ) -> tuple[Callable[..., subprocess.CompletedProcess[bytes]], list[list[str]]]:
        calls: list[list[str]] = []

        def measured(argv: list[str], **kwargs: object) -> subprocess.CompletedProcess[bytes]:
            index = len(calls)
            calls.append(argv.copy())
            report, exit_code, error = sequence[index]
            stdout = self._sequence_stdout(attempt, index)
            stderr = attempt / f"capacity-sequence-{index}.err"
            stdout.write_text(json.dumps(report) + "\n")
            stderr.write_text(error)
            lifecycle = attempt / f"capacity-sequence-{index}.json"
            lifecycle.write_text(json.dumps({"exitCode": exit_code, "groupClosed": True,
                "rawFdsClosed": True, "raw": [{"path": str(stdout)}, {"path": str(stderr)}]}))
            cast(Callable[[Path], None], kwargs["lifecycle_sink"])(lifecycle)
            return subprocess.CompletedProcess(argv, exit_code, stdout.read_bytes(), stderr.read_bytes())

        return measured, calls

    def _capacity_registry(self) -> tuple[Path, list[JsonObject], Path]:
        (self.root / "tmp").mkdir(exist_ok=True)
        state = self.root / "tmp/.cargo-capacity-guard-v2.json"
        state.write_text(json.dumps(guard.policy(self.root / "target")))
        other = self.root / "other"
        other.write_text("other protected bytes")
        refs: list[JsonObject] = []
        for path in (self.source, other):
            stat = path.stat()
            refs.append({**guard.file_record(path), "dev": stat.st_dev,
                         "ino": stat.st_ino, "mode": stat.st_mode})
        registry = self.root / "tmp/registry.json"
        registry.write_text(json.dumps({"schema": "krr-protected-refs-successor-v1",
                                       "physicalRefCount": 2, "refs": refs}))
        return registry, refs, other

    @staticmethod
    def _run_capacity_cli(registry: Path) -> subprocess.CompletedProcess[str]:
        cli = Path(bindings.__file__).resolve()
        return subprocess.run([sys.executable, str(cli), "--repo", str(registry.parents[1]),
            "--protected-registry", str(registry)], check=False, capture_output=True, text=True)
