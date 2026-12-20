"""CLI producerの入力境界と既存owner接続を検査する有限単体契約。"""
from __future__ import annotations
import secrets
import json
import os
import tempfile
import unittest

from pathlib import Path
from typing import cast
from unittest.mock import patch
import native_cli_build_bindings as bindings
import cargo_capacity_guard_native_cli_observation as guard
from cargo_capacity_guard import JsonObject
import produce_native_cli_build_receipt as producer
from native_build_cases_fixture import provide_rtk
import native_build_cases_inputs as inputs
import native_build_cases_capacity as capacity
import native_build_cases_cleanup as cleanup
import native_build_cases_toolchain as toolchain


def placeholder_producer_paths() -> tuple[Path, str, Path, str, Path, Path, Path]:
    path = Path("unused")
    return path, "0" * 64, path, "1" * 64, path, path, path


class InputAdmissionTests(inputs.Inputs, capacity.Capacity, cleanup.Cleanup, toolchain.Toolchain):
    pass


class AttemptCleanupTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name).resolve()
        self.attempt = self.root / "tmp/native-cli-managed-build" / ("a" * 64)
        self.attempt.parent.mkdir(parents=True)
        self.bound_source = self.root / "source.rs"
        self.bound_source.write_text("bound\n")
        self.target_binary = self.root / "target/debug/krr"
        self.target_binary.parent.mkdir(parents=True)
        self.target_binary.write_bytes(b"frozen elsewhere")

    def _fail_after_partial(self, *args: object) -> Path:
        attempt = cast(Path, args[-2])
        (attempt / "partial.bin").write_bytes(b"partial")
        raise RuntimeError("rejected")

    def test_failed_producer_removes_only_its_attempt(self) -> None:
        with (
            patch.object(secrets, "token_hex", return_value="a" * 64),
            patch.object(
                producer,
                "_produce_attempt",
                side_effect=self._fail_after_partial,
            ),
        ):
            with self.assertRaisesRegex(RuntimeError, "rejected"):
                producer.produce(self.root, *placeholder_producer_paths())
        self.assertFalse(self.attempt.exists())
        self.assertEqual(self.bound_source.read_text(), "bound\n")
        self.assertEqual(self.target_binary.read_bytes(), b"frozen elsewhere")

    def test_interrupted_producer_removes_only_its_attempt(self) -> None:
        with (
            patch.object(secrets, "token_hex", return_value="a" * 64),
            patch.object(producer, "_produce_attempt", side_effect=KeyboardInterrupt),
        ):
            with self.assertRaises(KeyboardInterrupt):
                producer.produce(self.root, *placeholder_producer_paths())
        self.assertFalse(self.attempt.exists())

    def test_successful_producer_preserves_frozen_attempt(self) -> None:
        receipt = self.attempt / "receipt.json"
        with (
            patch.object(secrets, "token_hex", return_value="a" * 64),
            patch.object(producer, "_produce_attempt", return_value=receipt),
        ):
            self.assertEqual(
                producer.produce(self.root, *placeholder_producer_paths()),
                receipt,
            )
        self.assertTrue(self.attempt.exists())


class JustEnvironmentTests(unittest.TestCase):
    def setUp(self) -> None:
        provide_rtk(self)

    def test_exact_environment_overlay_and_no_parent_mutation(self) -> None:
        base = {"PATH": os.environ["PATH"], "HOME": os.environ["HOME"], "SHLVL": "0"}
        original = dict(base)
        root = Path.cwd().resolve()
        child = bindings.guard_environment(base, root)
        self.assertEqual(base, original)
        self.assertEqual(child["PWD"], str(root))
        self.assertEqual(child["SHLVL"], "0")
        self.assertEqual(set(child) - set(base), {"PWD", "_"})

    def test_nonempty_just_selectors_and_different_rustflags_reject(self) -> None:
        for key in (*guard.EMPTY_JUST_ENVIRONMENT_KEYS, "RUSTFLAGS"):
            with self.subTest(key=key), patch.dict(os.environ, {key: "not-empty"}), \
                    self.assertRaises(RuntimeError):
                bindings.base_environment([])

    def test_environment_pins_only_passed_values_and_fixed_capacity_paths(self) -> None:
        environment = bindings.base_environment(["/unit/protected"])
        self.assertEqual(environment["CARGO"], " ".join(guard.cargo_proxy_command(environment)))
        self.assertEqual(environment["CARGO_BUILD_JOBS"], guard.JUST_DEFAULT_CONCURRENCY)
        self.assertEqual(environment["TEST_THREADS"], guard.JUST_DEFAULT_CONCURRENCY)
        self.assertEqual(environment["RUSTFLAGS"], "-D warnings")
        self.assertEqual(json.loads(environment["CARGO_CAPACITY_PROTECTED_REFS"]), ["/unit/protected"])
        self.assertTrue(all(environment[key] == "" for key in guard.EMPTY_JUST_ENVIRONMENT_KEYS))

    def test_ambient_just_job_and_cargo_overrides_do_not_change_managed_values(self) -> None:
        with patch.dict(os.environ, {"CARGO": "untrusted", "JOBS": "9", "TEST_THREADS": "7",
                                     "CARGO_BUILD_JOBS": "8"}):
            environment = bindings.base_environment([])
        self.assertEqual(environment["CARGO"], " ".join(guard.cargo_proxy_command(environment)))
        self.assertEqual(environment["CARGO_BUILD_JOBS"], guard.JUST_DEFAULT_CONCURRENCY)
        self.assertEqual(environment["TEST_THREADS"], guard.JUST_DEFAULT_CONCURRENCY)
        self.assertNotIn("JOBS", environment)

    def test_selected_rustup_toolchain_is_forwarded_to_managed_children(self) -> None:
        with patch.dict(os.environ, {"RUSTUP_TOOLCHAIN": "1.99.1"}):
            environment = bindings.base_environment([])
        self.assertEqual(environment["RUSTUP_TOOLCHAIN"], "1.99.1")

    def test_changed_just_export_defaults_are_rejected(self) -> None:
        text = (Path(__file__).resolve().parents[2] / "Justfile").read_text()
        changes = (
            ('NATIVE_JUST_EXECUTABLE := just_executable()', 'NATIVE_JUST_EXECUTABLE := "other"'),
            ('JOBS := env_var_or_default("JOBS", "2")', 'JOBS := env_var_or_default("JOBS", "3")'),
            ('export CARGO_BUILD_JOBS := JOBS', 'export CARGO_BUILD_JOBS := "3"'),
            ('export TEST_THREADS := env_var_or_default("TEST_THREADS", "2")',
             'export TEST_THREADS := env_var_or_default("TEST_THREADS", "3")'),
            ('export CARGO := env_var_or_default', 'CARGO := env_var_or_default'),
        )
        for original, replacement in changes:
            with self.subTest(original=original), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary).resolve()
                self.assertIn(original, text)
                (root / "Justfile").write_text(text.replace(original, replacement))
                with self.assertRaisesRegex(RuntimeError, "fixed Just route differs"):
                    bindings.validate_just(root)

    def test_extra_build_recipe_command_rejects_before_execution(self) -> None:
        source = Path(__file__).resolve().parents[2] / "Justfile"
        text = source.read_text()
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            (root / "Justfile").write_text(text)
            bindings.validate_just(root)
            proxy_route = 'CARGO := env_var_or_default("CARGO", RTK_PROXY_CMD + "cargo")\n'
            (root / "Justfile").write_text(text.replace(
                proxy_route,
                'CARGO := env_var_or_default("CARGO", RTK_CMD + "cargo")\n',
            ))
            with self.assertRaisesRegex(RuntimeError, "fixed Just route differs"):
                bindings.validate_just(root)
            (root / "Justfile").write_text(text)
            (root / "Justfile").write_text(text.replace("{{CARGO_BUILD}} build -p katana-render-runtime-cli\n",
                "{{CARGO_BUILD}} build -p katana-render-runtime-cli\n    echo unexpected\n"))
            with self.assertRaisesRegex(RuntimeError, "extra Just build command"):
                bindings.validate_just(root)
            host_route = (
                "rust-facts-host-prebuild:\n"
                "    bun scripts/runtime-bundles/runtime-rust-facts-host.ts prepare "
                "{{quote(REPO_ROOT)}} "
                '{{quote(REPO_ROOT + "/tmp/quality/rust-facts-host/current/receipt.json")}}\n'
            )
            (root / "Justfile").write_text(
                text.replace(host_route, host_route + "    echo unexpected\n")
            )
            with self.assertRaisesRegex(RuntimeError, "fixed Rust facts host prebuild route differs"):
                bindings.validate_just(root)


class CompletionBoundaryTests(unittest.TestCase):
    def test_missing_observation_fields_and_completed_self_assertion_reject(self) -> None:
        invalid: JsonObject = {"schema": guard.OBSERVATION_SCHEMA,
                                       "accepted": True, "status": "cargo-completed"}
        admission = guard.Admission({}, {}, Path("/unit"), {}, [], [],
                                             Path("/unit/state"), "0" * 64, ())
        with self.assertRaisesRegex(RuntimeError, "field set differs"):
            producer.completed_observation(invalid, {}, {}, {}, admission)

    def test_exclusive_receipt_cannot_replace_existing_artifact(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary).resolve() / "receipt.json"
            original = guard.exclusive_json(path, {"status": "failed"})
            with self.assertRaises(FileExistsError):
                guard.exclusive_json(path, {"status": "completed"})
            self.assertEqual(guard.file_record(path), original)


if __name__ == "__main__":
    unittest.main()
