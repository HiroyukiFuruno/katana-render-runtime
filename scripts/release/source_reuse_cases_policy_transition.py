from __future__ import annotations

import hashlib
import subprocess
import unittest
from pathlib import Path
from unittest.mock import patch

import html_performance_source_reuse as reuse
from source_reuse_cases_git_fixture import REVIEWED_MIGRATION_HEAD


class ZeroScrollPolicyTransitionTest(unittest.TestCase):
    def test_exact_program_changes_are_required(self) -> None:
        path = "scripts/release/html_performance_memory_policy.py"
        names = (path, reuse.ZERO_SCROLL_SELF)
        release = "scripts/release/verify-release-target.py"
        body = Path(reuse.__file__).read_bytes()
        self_record = (hashlib.sha256(body).hexdigest(), len(body))
        measured = dict.fromkeys((*names, release), ("0" * 64, 1))
        candidate = {path: ("1" * 64, 2), reuse.ZERO_SCROLL_SELF: self_record, release: ("2" * 64, 3)}
        modes = {**dict.fromkeys(names, "100644"), release: "100755"}
        with patch.object(reuse, "ZERO_SCROLL_REVIEWED_FILES", {path: candidate[path]}):
            def check(current: reuse.Records, new_modes: dict[str, str] = modes,
                      head: str = reuse.ZERO_SCROLL_MEASURED_HEAD) -> set[str]:
                return reuse._zero_scroll_policy_changes(head, current, measured, modes, new_modes)

            self.assertEqual(check(candidate), {*names, release})
            self.assertFalse(check({**candidate, path: ("2" * 64, 2)}))
            self.assertFalse(check({**candidate, "Cargo.lock": ("2" * 64, 2)}))
            self.assertFalse(check(candidate, {**modes, path: "100755"}))
            self.assertFalse(check(candidate, {**modes, release: "100644"}))
            self.assertFalse(check(candidate, head="a" * 40))


class ProgramPolicyTransitionTest(unittest.TestCase):
    def test_release_manifest_pin_normalization_requires_unique_exact_declarations(self) -> None:
        manifest = b'REQUIRED_RELEASE_MANIFEST_SHA256 = "' + b"a" * 64 + b'"\n'
        snapshot = b'RELEASE_VALIDATION_SNAPSHOT = "' + b"b" * 40 + b'"\n'
        old = manifest + snapshot + b"verify_release()\n"
        updated = old.replace(b"a" * 64, b"c" * 64).replace(b"b" * 40, b"d" * 40)
        self.assertEqual(reuse._release_manifest_pin_source(old), reuse._release_manifest_pin_source(updated))
        self.assertNotEqual(reuse._release_manifest_pin_source(old),
                            reuse._release_manifest_pin_source(updated.replace(b"verify_release", b"skip_release")))
        self.assertIsNone(reuse._release_manifest_pin_source(updated + manifest))
        self.assertIsNone(reuse._release_manifest_pin_source(updated.replace(b"d" * 40, b"d" * 39)))

    def test_v4_authenticates_fixed_historical_base_without_live_self_alias(self) -> None:
        repository = Path(__file__).resolve().parents[2]
        path = "scripts/release/html_performance_source_reuse.py"
        old = subprocess.check_output(["git", "-C", str(repository), "show",
                                       "a39bd810784a70c3bd34013256a437ad7239c9bd:" + path])
        base = subprocess.check_output(["git", "-C", str(repository), "show",
                                        reuse.SAME_BINARY_REVIEWED_BASE + ":" + path])
        self.assertTrue(reuse.v4_reassessment_program_change(
            path, old, base, old_mode="100644", new_mode="100644"))
        self.assertFalse(reuse.v4_reassessment_program_change(
            path, old, base + b" ", old_mode="100644", new_mode="100644"))

    def test_reviewed_program_migration_is_exact_and_mode_bound(self) -> None:
        repository = Path(__file__).resolve().parents[2]
        for path in ("scripts/release/publish-crates.sh",
                     "scripts/release/publish_crates_test.py",
                     "scripts/hooks/run_locked_command.py",
                     "scripts/hooks/run_locked_command_test.py",
                     "scripts/build/cargo_capacity_guard.py",
                     "scripts/build/cargo_capacity_guard_test.py",
                     "scripts/build/cargo_capacity_guard_state_integration_test.py",
                     "scripts/release/native_coverage_result.py",
                     "scripts/release/native_coverage_result_test.py",
                     "scripts/release/native_nextest_coverage_commands.py",
                     "scripts/release/native_nextest_root_coverage_test.py",
                     "scripts/release/html_performance_remote_evidence.py",
                     "scripts/release/produce_html_performance_evidence.py",
                     "scripts/release/produce_html_performance_evidence_test.py",
                     "scripts/release/html_performance_host_load_validation.py",
                     "scripts/release/html_performance_host_load_validation_test.py"):
            with self.subTest(path=path):
                old = subprocess.check_output(["git", "-C", str(repository), "show",
                                               reuse.SAME_BINARY_REVIEWED_BASE + ":" + path])
                current = subprocess.check_output(["git", "-C", str(repository), "show",
                                                   REVIEWED_MIGRATION_HEAD + ":" + path])
                self.assertTrue(reuse.reviewed_same_binary_migration(
                    path, old, current, old_mode="100644", new_mode="100644"))
                self.assertFalse(reuse.reviewed_same_binary_migration(
                    path, old + b" ", current, old_mode="100644", new_mode="100644"))
                self.assertFalse(reuse.reviewed_same_binary_migration(
                    path, old, current + b" ", old_mode="100644", new_mode="100644"))
                for old_mode, new_mode in (("100755", "100644"), ("100644", "100755"),
                                           (None, "100644"), ("100644", None)):
                    self.assertFalse(reuse.reviewed_same_binary_migration(
                        path, old, current, old_mode=old_mode, new_mode=new_mode))

    def test_historical_self_and_migrations_are_exact(self) -> None:
        repository = Path(__file__).resolve().parents[2]
        histories = ("6d2e83a2458f6fd297972ecb82ee22d359a4eab1",
                     "5d80409466a6edfec480516d7c0bb1e7969b7ae9",
                     "be3ef664076b9e52db78da63a10964b93cf4d48b")
        paths = ("scripts/release/html_performance_source_reuse.py",
                 "scripts/release/html_performance_source_reuse_test.py",
                 "scripts/release/html_performance_source_reuse_cli.py",
                 "scripts/release/html_performance_source_reuse_cli_test.py",
                 "scripts/release/verify_html_performance_evidence_test.py",
                 "scripts/release/verify_html_performance_evidence.py")
        for head in histories:
            for path in paths:
                with self.subTest(head=head, path=path):
                    base = subprocess.check_output(["git", "-C", str(repository), "show",
                                                    reuse.SAME_BINARY_REVIEWED_BASE + ":" + path])
                    historical = subprocess.check_output(["git", "-C", str(repository), "show",
                                                          head + ":" + path])
                    def check(before: bytes, after: bytes, mode: str = "100644",
                              current_path: str = path) -> bool:
                        return reuse.reviewed_same_binary_migration(
                            current_path, before, after, old_mode="100644", new_mode=mode)
                    self.assertTrue(check(base, historical))
                    self.assertFalse(check(base + b" ", historical))
                    self.assertFalse(check(base, historical + b" "))
                    self.assertFalse(check(base, historical, "100755"))
                    if path.endswith("html_performance_source_reuse.py"):
                        self.assertFalse(reuse.reviewed_same_binary_self(historical))
                        self.assertTrue(reuse.reviewed_same_binary_self(historical, allow_historical=True))
                        self.assertFalse(reuse.reviewed_same_binary_self(
                            historical + b"\n# unknown\n", allow_historical=True))
                        self.assertFalse(reuse.reviewed_same_binary_self(
                            historical + b'\nSELF_MODULE_CANONICAL_SHA256 = "' + b"0" * 64 + b'"\n',
                            allow_historical=True))
                        self.assertFalse(reuse.reviewed_same_binary_self(
                            historical.replace(b"SELF_MODULE_CANONICAL_SHA256", b"UNKNOWN_CONSTANT", 1),
                            allow_historical=True))

    def test_reviewed_self_rejects_body_constant_duplicate_and_mode_changes(self) -> None:
        repository = Path(__file__).resolve().parents[2]
        path = "scripts/release/html_performance_source_reuse.py"
        old = subprocess.check_output(["git", "-C", str(repository), "show",
                                       reuse.SAME_BINARY_REVIEWED_BASE + ":" + path])
        current = subprocess.check_output(["git", "-C", str(repository), "show",
                                           REVIEWED_MIGRATION_HEAD + ":" + path])
        def check(data: bytes, mode: str = "100644") -> bool:
            return reuse.reviewed_same_binary_migration(path, old, data,
                                                        old_mode="100644", new_mode=mode)
        self.assertTrue(check(current))
        self.assertFalse(check(current + b"\n# unknown\n"))
        pin_key = b'SELF_MODULE_CANONICAL_SHA256 = "'
        self.assertIn(pin_key, current)
        self.assertFalse(check(current.replace(pin_key, pin_key + b"f", 1)))
        self.assertFalse(check(current + b'\nSELF_MODULE_CANONICAL_SHA256 = "' + b"0" * 64 + b'"\n'))
        self.assertFalse(check(current, "100755"))
        self.assertFalse(reuse.reviewed_same_binary_migration(path, old + b" ", current,
                                                              old_mode="100644", new_mode="100644"))
