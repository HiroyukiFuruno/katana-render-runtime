from __future__ import annotations

import hashlib
import subprocess
import tempfile
import unittest
from collections.abc import Sequence
from pathlib import Path

import html_performance_source_reuse as reuse
from html_performance_source_reuse import validate_reuse_source
from verify_html_performance_evidence import committed_records
from source_reuse_cases_git_fixture import git


class SourceReuseTest(unittest.TestCase):
    def test_parse5_cohort_requires_exact_pair_and_same_binary_scope(self) -> None:
        repository = Path(__file__).resolve().parents[2]
        measured_head = reuse.SAME_BINARY_REVIEWED_BASE
        parse5_update = "6d2e83a2458f6fd297972ecb82ee22d359a4eab1"
        eligible_head = "a" * 40
        names = ("package.json", "bun.lock", "Cargo.lock")
        old_bytes = {name: (b"cargo" if name == "Cargo.lock" else
                     subprocess.check_output(["git", "-C", str(repository), "show",
                                              measured_head + ":" + name])) for name in names}
        new_bytes = {name: (b"cargo" if name == "Cargo.lock" else
                     subprocess.check_output(["git", "-C", str(repository), "show",
                                              parse5_update + ":" + name])) for name in names}
        def record(value: bytes) -> tuple[str, int]:
            return hashlib.sha256(value).hexdigest(), len(value)
        measured = {name: record(value) for name, value in old_bytes.items()}
        current = {name: record(value) for name, value in new_bytes.items()}
        old_modes = {name: "100644" for name in names}
        new_modes = dict(old_modes)
        def text_query(args: Sequence[str]) -> str:
            if args[0] == "rev-parse":
                return eligible_head
            if args[0] == "merge-base":
                return measured_head
            if args[0] == "status":
                return ""
            raise AssertionError(args)
        def bytes_query(args: Sequence[str]) -> bytes:
            if args[0] == "show":
                return old_bytes[args[1].split(":", 1)[1]]
            if args[0] == "ls-tree":
                modes = old_modes if args[-1] == measured_head else new_modes
                return b"".join(f"{mode} blob {'0' * 40}\t{name}\0".encode()
                                for name, mode in sorted(modes.items()))
            raise AssertionError(args)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            for name, data in new_bytes.items():
                (root / name).write_bytes(data)
            def check(*, enabled: bool = True) -> reuse.SourceReuseContext:
                return validate_reuse_source(root, measured_head, current, measured, text_query, bytes_query,
                                             same_binary_rust=enabled)
            self.assertEqual(set(check().changed_paths), {"package.json", "bun.lock"})
            with self.assertRaises(ValueError):
                check(enabled=False)
            self.assertFalse(reuse._reviewed_parse5_cohort(
                root, "b" * 40, current, measured, old_modes, new_modes, bytes_query))
            for name in ("package.json", "bun.lock"):
                original = new_bytes[name]
                invalid = [old_bytes[name], original + b" "]
                if name == "bun.lock":
                    invalid.extend((original.replace(b'"entities": "^9.0.0"', b'"entities": "^8.0.0"'),
                                    original.replace(b"sha512-EcR/6W", b"sha512-FcR/6W")))
                for changed in invalid:
                    with self.subTest(path=name, changed=changed == old_bytes[name]):
                        (root / name).write_bytes(changed)
                        current[name] = record(changed)
                        with self.assertRaises(ValueError):
                            check()
                (root / name).write_bytes(original)
                current[name] = record(original)
                new_modes[name] = "100755"
                with self.assertRaises(ValueError):
                    check()
                new_modes[name] = "100644"
            current["Cargo.lock"] = record(b"changed")
            with self.assertRaises(ValueError):
                check()
            current["Cargo.lock"] = measured["Cargo.lock"]
            new_modes["extra/Cargo.lock"] = "100644"
            current["extra/Cargo.lock"] = record(b"new")
            with self.assertRaises(ValueError):
                check()

    def test_same_binary_source_scope_and_real_git_membership(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            paths = {
                "crates/katana-render-runtime/src/old.rs": b"old",
                "crates/katana-render-runtime/src/deleted.rs": b"deleted",
                "crates/katana-render-runtime/vendor/svg-engine/usvg/writer.rs": b"vendor",
                "crates/katana-render-runtime/vendor/svg-engine/PROVENANCE.json": b"metadata",
                "crates/katana-render-runtime/build.rs": b"build",
                "Cargo.lock": b"lock",
                "tests/fixtures/input.html": b"input",
            }
            for name, data in paths.items():
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
            git(root, "init", "-q")
            git(root, "add", ".")
            git(root, "-c", "user.name=Unit", "-c", "user.email=unit@example.invalid",
                "commit", "-qm", "old")
            old = git(root, "rev-parse", "HEAD").strip()
            (root / "crates/katana-render-runtime/src/old.rs").write_bytes(b"changed")
            (root / "crates/katana-render-runtime/src/deleted.rs").unlink()
            (root / "crates/katana-render-runtime/src/new.rs").write_bytes(b"new")
            git(root, "add", "-A")
            git(root, "-c", "user.name=Unit", "-c", "user.email=unit@example.invalid",
                "commit", "-qm", "new")
            current = git(root, "rev-parse", "HEAD").strip()
            measured = committed_records(root, old)
            live = committed_records(root, current)
            def text_query(args: Sequence[str]) -> str:
                return git(root, *args)
            def bytes_query(args: Sequence[str]) -> bytes:
                return subprocess.check_output(["git", "-C", str(root), *args])
            def check(*, same_binary: bool = True) -> reuse.SourceReuseContext:
                return validate_reuse_source(root, old, live, measured, text_query, bytes_query,
                                             same_binary_rust=same_binary)
            self.assertTrue(check().artifact_equivalence)
            with self.assertRaises(ValueError):
                check(same_binary=False)
            (root / "Cargo.lock").write_bytes(b"dirty")
            with self.assertRaises(ValueError):
                check()
            (root / "Cargo.lock").write_bytes(b"lock")
            vendor = root / "crates/katana-render-runtime/vendor/svg-engine/usvg/writer.rs"
            vendor.write_bytes(b"changed")
            git(root, "add", str(vendor))
            git(root, "-c", "user.name=Unit", "-c", "user.email=unit@example.invalid",
                "commit", "-qm", "unsynchronised vendor")
            live = committed_records(root, git(root, "rev-parse", "HEAD").strip())
            with self.assertRaisesRegex(ValueError, "provenance cohort differs"):
                check()
            vendor.write_bytes(b"vendor")
            git(root, "add", str(vendor))
            git(root, "-c", "user.name=Unit", "-c", "user.email=unit@example.invalid",
                "commit", "-qm", "restore vendor")
            live = committed_records(root, git(root, "rev-parse", "HEAD").strip())
            for name in ("Cargo.lock", "crates/katana-render-runtime/build.rs",
                         "tests/fixtures/input.html",
                         "crates/katana-render-runtime/vendor/svg-engine/PROVENANCE.json"):
                path = root / name
                original = path.read_bytes()
                path.write_bytes(original + b"changed")
                git(root, "add", name)
                git(root, "-c", "user.name=Unit", "-c", "user.email=unit@example.invalid",
                    "commit", "-qm", "unsafe")
                live = committed_records(root, git(root, "rev-parse", "HEAD").strip())
                with self.subTest(path=name), self.assertRaises(ValueError):
                    check()
                path.write_bytes(original)
                git(root, "add", name)
                git(root, "-c", "user.name=Unit", "-c", "user.email=unit@example.invalid",
                    "commit", "-qm", "restore")
                live = committed_records(root, git(root, "rev-parse", "HEAD").strip())
            (root / "crates/katana-render-runtime/src/new.rs").chmod(0o755)
            git(root, "update-index", "--chmod=+x", "crates/katana-render-runtime/src/new.rs")
            git(root, "-c", "user.name=Unit", "-c", "user.email=unit@example.invalid",
                "commit", "-qm", "unsafe mode")
            live = committed_records(root, git(root, "rev-parse", "HEAD").strip())
            with self.assertRaises(ValueError):
                check()
