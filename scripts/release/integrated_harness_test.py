from __future__ import annotations

import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch

import freshness_holds
import freshness_locks
import integrated_harness as locks
import update_html_performance_harness_lock as updater


def package(name: str, version: str, byte: str, *edges: str) -> str:
    source = f'source = "{locks.REGISTRY}"\nchecksum = "{byte * 64}"\n' if byte else ""
    return (f'[[package]]\nname = "{name}"\nversion = "{version}"\n'
            f'{source}dependencies = {json.dumps(edges)}\n')


REFERENCE = package(locks.RUNTIME, "0.4.23", "a")
CANDIDATE = package(locks.RUNTIME, "0.4.28", "", locks.HTML)
CAPTURE = package("image", "0.25.10", "b", "smallvec") + package("url", "2.5.9", "c")
OLD = package("smallvec", "1.16.4", "d")
NEW = package("smallvec", "1.16.7", "e")
OWNER = package(locks.HTML, "0.4.27", "f", "image", "url")
DRIVER = "krr-html-performance-harness"
HEADER = "version = 4\n"
PARENT = (HEADER + REFERENCE + CAPTURE + OLD + package(DRIVER, "0.1.0", "", locks.RUNTIME, "image", "url")).encode()
ROOT = (HEADER + CANDIDATE + OWNER + CAPTURE + NEW).encode()
HARNESS = ROOT + (REFERENCE + package(DRIVER, "0.1.0", "", "katana-render-runtime 0.4.23",
                                     "katana-render-runtime 0.4.28", "image", "url")).encode()


class IntegratedHarnessTest(unittest.TestCase):
    def setUp(self) -> None:
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.root = Path(workspace.name)
        runtime = self.root / "crates" / locks.RUNTIME / "Cargo.toml"
        runtime.parent.mkdir(parents=True)
        runtime.write_text('[dependencies]\nkatana-render-html = "0.4.27"\n')
        self.harness = self.root / locks.HARNESS.with_suffix(".lock")
        self.harness.parent.mkdir(parents=True)
        self.harness.write_bytes(HARNESS)
        (self.root / "Cargo.lock").write_bytes(ROOT)
        self.policy = self.root / updater.GATE
        self.policy.parent.mkdir(parents=True)
        self.policy.write_text(f'LOCK_SHA = "{"b" * 64}"\n')

    def test_product_and_harness_use_current_dependencies_without_downgrading_root(self) -> None:
        runner = Mock()
        with patch.object(updater, "load_pinned_parent_lock", return_value=PARENT):
            digest = updater.run_update(["cargo"], self.root, runner)
        runner.assert_called_once_with(["cargo", "update", "--manifest-path", str(locks.HARNESS)],
                                       cwd=self.root, check=True)
        self.assertEqual((self.root / "Cargo.lock").read_bytes(), ROOT)
        self.assertEqual(digest, hashlib.sha256(HARNESS).hexdigest())
        self.assertIn(digest, self.policy.read_text())
        with patch.object(freshness_holds, "load_pinned_parent_lock", return_value=PARENT):
            freshness_holds.verify_current_utf8_iter_retention(self.root)

    def test_each_arm_and_every_shared_record_are_bound(self) -> None:
        for before, after in (
            (NEW, OLD), ("e" * 64, "9" * 64), ("a" * 64, "9" * 64), ("f" * 64, "9" * 64),
            ('"image", "url"', '"image"'), ('"katana-render-runtime 0.4.23", ', ""),
            ('"katana-render-runtime 0.4.28", ', ""), ('"0.4.28"', '"0.4.29"'),
            ('"katana-render-html"]', '"image"]'), (OWNER, OWNER.replace("0.4.27", "0.4.26")),
            ('0.4.28", "image", "url"', '0.4.28", "image"'),
        ):
            changed = HARNESS.replace(before.encode(), after.encode())
            self.assertNotEqual(changed, HARNESS)
            with self.subTest(change=before), self.assertRaises(ValueError):
                locks.verify_integrated_locks(PARENT, ROOT, changed)

    def test_failed_update_keeps_both_locks_and_gate(self) -> None:
        def break_owner(args: list[str], *, cwd: Path, check: bool) -> subprocess.CompletedProcess[bytes]:
            self.assertEqual(cwd, self.root)
            self.assertTrue(check)
            self.harness.write_bytes(HARNESS.replace(b"f" * 64, b"8" * 64))
            return subprocess.CompletedProcess(args, 0, stdout=b"")
        policy = self.policy.read_bytes()
        with patch.object(updater, "load_pinned_parent_lock", return_value=PARENT), self.assertRaises(ValueError):
            updater.run_update(["cargo"], self.root, break_owner)
        self.assertEqual((self.root / "Cargo.lock").read_bytes(), ROOT)
        self.assertEqual(self.harness.read_bytes(), HARNESS)
        self.assertEqual(self.policy.read_bytes(), policy)

    def test_both_updates_must_be_empty_even_for_legacy_retained_versions(self) -> None:
        stale = {("Updating", "smallvec", "1.16.4", "1.16.7")}
        for results, expected in (([stale], False), ([set(), stale], False), ([set(), set()], True)):
            with patch.object(freshness_locks, "_pending_updates", side_effect=results) as check:
                self.assertEqual(freshness_locks.rust_lock_is_latest_compatible(self.root), expected)
                self.assertEqual(check.call_count, len(results))
