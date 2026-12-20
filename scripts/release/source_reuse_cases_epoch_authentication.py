from __future__ import annotations

import hashlib
import subprocess
import unittest
from pathlib import Path
from unittest.mock import patch

import html_evidence_authentication as authentication
import html_evidence_program_types as program_types
import html_performance_source_reuse as reuse
from verify_html_performance_evidence import committed_records
from source_reuse_cases_git_fixture import git, REVIEWED_MIGRATION_HEAD


class ProgramAuthenticationTest(unittest.TestCase):
    def test_reviewed_program_membership_accepts_only_fixed_coverage_test(self) -> None:
        repository = Path(__file__).resolve().parents[2]
        base, live = reuse.SAME_BINARY_REVIEWED_BASE, "d" * 40
        self_path = "scripts/release/html_performance_source_reuse.py"
        addition = "scripts/build/cargo_capacity_guard_root_scope_test.py"
        old = subprocess.check_output(["git", "-C", str(repository), "show", base + ":" + self_path])
        current, added = (
            subprocess.check_output(["git", "-C", str(repository), "show",
                                     REVIEWED_MIGRATION_HEAD + ":" + path])
            for path in (self_path, addition)
        )
        def record(data: bytes) -> tuple[str, int]:
            return hashlib.sha256(data).hexdigest(), len(data)
        base_records = {self_path: record(old)}
        def authenticate(candidate: dict[str, tuple[str, int]], *, mode: str = "100644",
                         actual: dict[str, tuple[str, int]] | None = None) -> object:
            def tree(records: dict[str, tuple[str, int]]) -> bytes:
                return b"".join(f"{mode if path == addition else '100644'} blob {'0' * 40}\t{path}\0".encode()
                                for path in records)
            def git_bytes(_root: Path, arguments: tuple[str, ...], **_kwargs: object) -> bytes:
                if arguments[0] == "ls-tree":
                    return tree(base_records if arguments[-1] == base else candidate)
                if arguments[0] == "show":
                    return old if arguments[1].startswith(base + ":") else current
                raise AssertionError("unexpected Git query")
            def items(records: dict[str, tuple[str, int]]) -> tuple[tuple[str, str, int], ...]:
                return tuple((path, sha, size) for path, (sha, size) in sorted(records.items()))
            with (patch.object(authentication, "committed_records", side_effect=lambda _root, head, **_kwargs:
                               base_records if head == base else actual if actual is not None else candidate),
                  patch.object(authentication, "_git_output", side_effect=git_bytes),
                  patch.object(program_types, "git", return_value=base)):
                return authentication._v3_authenticate_programs(repository, base, items(base_records),
                    ((live, items(candidate)),), git_query=None, memory_policy_version="html-memory-v4")
        live_records = {self_path: record(current), addition: record(added)}
        self.assertTrue(authenticate(live_records))
        self.assertTrue(authenticate({self_path: record(current)}))
        for candidate in ({**live_records, addition: record(added + b" ")},
                          {**live_records, addition: (record(added)[0], len(added) + 1)},
                          {self_path: record(current), addition + ".unknown": record(added)},
                          {addition: record(added)}):
            with self.subTest(candidate=candidate), self.assertRaises(ValueError):
                authenticate(candidate)
        with self.assertRaises(ValueError):
            authenticate(live_records, mode="100755")
        with self.assertRaises(ValueError):
            authenticate(live_records, actual={self_path: record(current)})

    def test_selector_program_migration_reauthenticates_fixed_epoch(self) -> None:
        repository = Path(__file__).resolve().parents[2]
        base, live = reuse.SAME_BINARY_REVIEWED_BASE, "d" * 40
        paths = ("scripts/release/html_performance_source_reuse.py",
                 "scripts/release/produce_html_performance_evidence.py",
                 "scripts/release/produce_html_performance_evidence_test.py",
                 "scripts/release/html_performance_host_load_validation.py",
                 "scripts/release/html_performance_host_load_validation_test.py")
        old = {path: subprocess.check_output(["git", "-C", str(repository), "show", base + ":" + path])
               for path in paths}
        current = {path: subprocess.check_output(["git", "-C", str(repository), "show",
                                                  REVIEWED_MIGRATION_HEAD + ":" + path])
                   for path in paths}

        def records(blobs: dict[str, bytes]) -> dict[str, tuple[str, int]]:
            return {path: (hashlib.sha256(data).hexdigest(), len(data)) for path, data in blobs.items()}

        def tree() -> bytes:
            return b"".join(f"100644 blob {'0' * 40}\t{path}\0".encode() for path in paths)

        def git_bytes(_root: Path, arguments: tuple[str, ...], **_kwargs: object) -> bytes:
            if arguments[0] == "ls-tree":
                return tree()
            if arguments[0] == "show":
                head, path = arguments[1].split(":", 1)
                return (old if head == base else current)[path]
            raise AssertionError("unexpected Git query")

        base_records, live_records = records(old), records(current)
        items = tuple((path, sha, size) for path, (sha, size) in sorted(base_records.items()))
        live_items = tuple((path, sha, size) for path, (sha, size) in sorted(live_records.items()))
        with (patch.object(authentication, "committed_records",
                           side_effect=lambda _root, head, **_kwargs:
                           base_records if head == base else live_records),
              patch.object(authentication, "_git_output", side_effect=git_bytes),
              patch.object(program_types, "git", return_value=base)):
            self.assertEqual(authentication._v3_authenticate_programs(
                repository, base, items, ((live, live_items),), git_query=None,
                memory_policy_version="html-memory-v4"), items)

    def test_fixed_epoch_authenticates_programs_at_the_same_commit(self) -> None:
        root = Path(__file__).resolve().parents[2]
        head = git(root, "rev-parse", "HEAD").strip()
        records = committed_records(root, head)
        programs = tuple(
            (path, digest, size) for path, (digest, size) in sorted(records.items())
            if path.startswith("scripts/") or path == "Justfile"
        )
        with patch.object(reuse, "reviewed_same_binary_migration",
                          side_effect=AssertionError("same commit needs no program migration")):
            self.assertEqual(authentication._v3_authenticate_programs(
                root, head, programs, ((head, programs),), git_query=None,
                memory_policy_version="html-memory-v4",
            ), programs)
            path, digest, size = programs[0]
            forged = ((path, digest, size + 1), *programs[1:])
            for endpoint in (programs[1:], forged):
                with self.assertRaisesRegex(ValueError, "live program source differs from Git"):
                    authentication._v3_authenticate_programs(
                        root, head, programs, ((head, endpoint),), git_query=None,
                        memory_policy_version="html-memory-v4",
                    )

    def test_fixed_epoch_accepts_exact_historical_controller_program(self) -> None:
        repository = Path(__file__).resolve().parents[2]
        base = reuse.SAME_BINARY_REVIEWED_BASE
        history = "6d2e83a2458f6fd297972ecb82ee22d359a4eab1"
        paths = ("scripts/release/html_performance_source_reuse.py",
                 "scripts/release/html_performance_source_reuse_test.py")
        def blobs(head: str) -> dict[str, bytes]:
            return {path: subprocess.check_output(
                ["git", "-C", str(repository), "show", head + ":" + path]) for path in paths}
        old, current = blobs(base), blobs(history)
        def records(values: dict[str, bytes]) -> dict[str, tuple[str, int]]:
            return {path: (hashlib.sha256(data).hexdigest(), len(data)) for path, data in values.items()}
        old_records, historical_records = records(old), records(current)
        tree = b"".join(f"100644 blob {'0' * 40}\t{path}\0".encode() for path in paths)
        def git_bytes(_root: Path, arguments: tuple[str, ...], **_kwargs: object) -> bytes:
            if arguments[0] == "ls-tree":
                return tree
            if arguments[0] == "show":
                head, path = arguments[1].split(":", 1)
                return (old if head == base else current)[path]
            raise AssertionError("unexpected Git query")
        items = tuple((path, sha, size) for path, (sha, size) in sorted(old_records.items()))
        history_items = tuple((path, sha, size) for path, (sha, size) in sorted(historical_records.items()))
        with (patch.object(authentication, "committed_records", side_effect=lambda _root, head, **_kwargs:
                           old_records if head == base else historical_records),
              patch.object(authentication, "_git_output", side_effect=git_bytes),
              patch.object(program_types, "git", return_value=base)):
            self.assertEqual(authentication._v3_authenticate_programs(
                repository, base, items, ((history, history_items),), git_query=None,
                memory_policy_version="html-memory-v4"), items)
