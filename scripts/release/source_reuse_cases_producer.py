from __future__ import annotations

import hashlib
import subprocess
import unittest
from pathlib import Path

import html_performance_source_reuse as reuse
from verify_html_performance_evidence import _v3_authenticate_programs, committed_records
from source_reuse_cases_git_fixture import git, historical_reuse_endpoint


class ProducerReuseTest(unittest.TestCase):
    def test_reviewed_producer_cohort_reaches_budget_epoch(self) -> None:
        root = Path(__file__).resolve().parents[2]
        for name in ("produce_html_performance_evidence.py", "produce_html_performance_evidence_test.py"):
            path = "scripts/release/" + name
            current = subprocess.check_output(["git", "-C", str(root), "show", "189281be:" + path])
            new_record = (hashlib.sha256(current).hexdigest(), len(current))
            new_mode = git(root, "ls-tree", "189281be", "--", path).split()[0]
            for head in ("70c3981a0df4f3a3833b4833bb78248a08602ee3", "9e88ede8", "a476765c"):
                old = subprocess.check_output(["git", "-C", str(root), "show", head + ":" + path])
                old_record = (hashlib.sha256(old).hexdigest(), len(old))
                old_mode = git(root, "ls-tree", head, "--", path).split()[0]
                unknown = (hashlib.sha256(current + b" ").hexdigest(), len(current) + 1)
                with self.subTest(path=path, head=head):
                    self.assertTrue(reuse.validation_cohort_change(path, old_record, new_record, old_mode, new_mode))
                    self.assertFalse(reuse.validation_cohort_change(path, old_record, unknown, old_mode, new_mode))
                    self.assertFalse(reuse.validation_cohort_change(path, old_record, new_record, old_mode, "100755"))

    def test_cpu_validation_cohort_and_current_auth_module(self) -> None:
        root = Path(__file__).resolve().parents[2]
        for name in ("html_performance_host_load_validation.py", "html_performance_host_load_validation_test.py",
                     "html_performance_source_reuse.py", "html_performance_source_reuse_test.py"):
            path = "scripts/release/" + name
            old = subprocess.check_output(["git", "-C", str(root), "show", "a476765c:" + path])
            endpoint = reuse.SAME_BINARY_REVIEWED_BASE if name.startswith("html_performance_source_reuse") else "189281be"
            current = subprocess.check_output(["git", "-C", str(root), "show", endpoint + ":" + path])
            old_record = (hashlib.sha256(old).hexdigest(), len(old))
            new_record = (hashlib.sha256(current).hexdigest(), len(current))
            unknown = (hashlib.sha256(current + b" ").hexdigest(), len(current) + 1)
            with self.subTest(path=path):
                self.assertTrue(reuse.validation_cohort_change(path, old_record, new_record, "100644", "100644"))
                self.assertFalse(reuse.validation_cohort_change(path, old_record, unknown, "100644", "100644"))
                self.assertFalse(reuse.validation_cohort_change(path, old_record, new_record, "100644", "100755"))
                if name == "html_performance_source_reuse_test.py":
                    live = (root / path).read_bytes()
                    live_record = (hashlib.sha256(live).hexdigest(), len(live))
                    self.assertFalse(reuse.validation_cohort_change(path, old_record, live_record, "100644", "100644"))
                if name == "html_performance_source_reuse.py":
                    self.assertTrue(reuse.known_auth_program_change(path, old, current))
                    self.assertFalse(reuse.known_auth_program_change(path, old, current + b" "))

    def test_historical_validation_cohort_auth_module_is_retained(self) -> None:
        root = Path(__file__).resolve().parents[2]
        path = "scripts/release/html_performance_source_reuse.py"
        heads = ("70c3981a0df4f3a3833b4833bb78248a08602ee3", "3469ac28", "7d8c4c0ed9bb6ea4fb0efe3f0ab232db40a9976c")
        blobs = [subprocess.check_output(["git", "-C", str(root), "show", head + ":" + path])
                 for head in heads]
        records = [(hashlib.sha256(blob).hexdigest(), len(blob)) for blob in blobs]
        modes = [git(root, "ls-tree", head, "--", path).split()[0] for head in heads]
        for index in (1, 2):
            self.assertTrue(reuse.validation_cohort_change(path, records[0], records[index], modes[0], modes[index]))
            self.assertFalse(reuse.validation_cohort_change(path, records[0],
                             (hashlib.sha256(blobs[index] + b" ").hexdigest(), len(blobs[index]) + 1),
                             modes[0], modes[index]))
            self.assertFalse(reuse.validation_cohort_change(path, records[0], records[index], modes[0], "100755"))

    def test_historical_validation_cohort_actual_git_endpoints(self) -> None:
        root = Path(__file__).resolve().parents[2]
        old_head = "70c3981a0df4f3a3833b4833bb78248a08602ee3"
        new_head = git(root, "rev-parse", "3469ac28").strip()
        prior_head = "7d8c4c0ed9bb6ea4fb0efe3f0ab232db40a9976c"
        def items(head: str) -> tuple[tuple[str, str, int], ...]:
            records = committed_records(root, head)
            return tuple((path, checksum, size) for path, (checksum, size) in sorted(records.items())
                         if path.startswith("scripts/") or path == "Justfile")
        old_items = items(old_head)
        self.assertEqual(_v3_authenticate_programs(root, old_head, old_items,
                         ((new_head, items(new_head)), (prior_head, items(prior_head))),
                         git_query=None), old_items)

    def test_reviewed_fact_cache_program_changes_are_exact(self) -> None:
        root = Path(__file__).resolve().parents[2]
        old_head = "3469ac28"
        new_head = "4d7dabbbfb8f848fcadf2b3ce1c5b6e83789747a"
        for name in ("verify_html_performance_evidence.py", "verify_html_performance_evidence_test.py"):
            path = "scripts/release/" + name
            blobs = [subprocess.check_output(["git", "-C", str(root), "show", head + ":" + path])
                     for head in (old_head, new_head)]
            records = [(hashlib.sha256(blob).hexdigest(), len(blob)) for blob in blobs]
            modes = [git(root, "ls-tree", head, "--", path).split()[0] for head in (old_head, new_head)]
            with self.subTest(path=path):
                self.assertTrue(reuse.validation_cohort_change(path, records[0], records[1], modes[0], modes[1]))
                self.assertFalse(reuse.validation_cohort_change(path, records[0],
                                 (hashlib.sha256(blobs[1] + b" ").hexdigest(), len(blobs[1]) + 1), modes[0], modes[1]))
                self.assertFalse(reuse.validation_cohort_change(path, records[0], records[1], modes[0], "100755"))
        path = "scripts/release/html_performance_source_reuse.py"
        old = subprocess.check_output(["git", "-C", str(root), "show", old_head + ":" + path])
        current = (root / path).read_bytes()
        self.assertTrue(reuse.known_auth_program_change(path, old, current))
        self.assertFalse(reuse.known_auth_program_change(path, old + b" ", current))
        self.assertFalse(reuse.known_auth_program_change(path, old, current + b" "))
        test_path = "scripts/release/html_performance_source_reuse_test.py"
        test_old = subprocess.check_output(["git", "-C", str(root), "show", "7d8c4c0ed9bb6ea4fb0efe3f0ab232db40a9976c:" + test_path])
        test_new = historical_reuse_endpoint(root, test_path)
        old_record = (hashlib.sha256(test_old).hexdigest(), len(test_old))
        new_record = (hashlib.sha256(test_new).hexdigest(), len(test_new))
        self.assertTrue(reuse.validation_cohort_change(test_path, old_record, new_record, "100644", "100644"))
        self.assertFalse(reuse.validation_cohort_change(test_path, old_record, new_record, "100644", "100755"))
        live = (root / test_path).read_bytes()
        self.assertFalse(reuse.validation_cohort_change(
            test_path, old_record, (hashlib.sha256(live).hexdigest(), len(live)), "100644", "100644"))
