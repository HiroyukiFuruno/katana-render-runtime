from __future__ import annotations

import subprocess
import tempfile
import unittest
from pathlib import Path

import html_performance_source_reuse as reuse
from verify_html_performance_evidence import _verified_reuse_context
from source_reuse_cases_git_fixture import _reviewed_resource_reuse_test, git


class HtmlReleaseReuseTest(unittest.TestCase):
    def fixture(self, root: Path, case: str) -> tuple[str, str]:
        repository = Path(__file__).resolve().parents[2]
        baseline = "b9cf37535ba374b62fee4e889f9c58f58f1ab8dc"
        parent = "crates/katana-render-runtime/src/renderer/backends/html_interactive/session.rs"
        child = "crates/katana-render-runtime/src/renderer/backends/html_interactive/session_resource_reuse_tests.rs"
        document = "docs/release.md"
        def original(path: str) -> bytes:
            return subprocess.check_output(["git", "-C", str(repository), "show", baseline + ":" + path])
        def write(path: str, content: bytes) -> None:
            target = root / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(content)
        previous_parent = original(parent)
        previous_document = original(document)
        child_bytes = _reviewed_resource_reuse_test(repository, child)
        suffix = b'\n#[cfg(test)]\n#[path = "session_resource_reuse_tests.rs"]\nmod resource_reuse_tests;\n'
        removed_line = b'- \x60Test and Build (macos-15-intel, mac-x64)\x60\n'
        write(parent, previous_parent)
        write(document, previous_document)
        write("other.rs", b"unchanged")
        if case == "existing_child":
            write(child, child_bytes)
        git(root, "init", "-q")
        git(root, "add", ".")
        git(root, "-c", "user.name=Unit", "-c", "user.email=unit@example.invalid",
            "commit", "-qm", "baseline")
        measured_head = git(root, "rev-parse", "HEAD").strip()
        if case != "doc_only":
            if case != "child_only":
                effective_suffix = suffix
                if case == "bad_cfg":
                    effective_suffix = suffix.replace(b"cfg(test)", b"cfg(not(test))")
                if case == "wrong_module":
                    effective_suffix = suffix.replace(b"mod resource_reuse_tests;", b"mod other;")
                if case == "duplicate":
                    effective_suffix += suffix
                if case == "parent_body":
                    effective_suffix += b"fn injected() {}\n"
                write(parent, previous_parent + effective_suffix)
            if case != "parent_only":
                write(child, child_bytes + (b" " if case == "bad_child" else b""))
        if case != "html_only":
            changed_document = previous_document.replace(removed_line, b"", 1)
            if case == "doc_extra":
                changed_document += b" "
            write(document, changed_document)
        if case == "unknown_add":
            write("other2.rs", b"unexpected")
        if case == "unknown_remove":
            (root / "other.rs").unlink()
        if case in {"new_mode", "doc_mode"}:
            (root / (child if case == "new_mode" else document)).chmod(0o755)
        git(root, "add", "-A")
        if case in {"new_mode", "doc_mode"}:
            git(root, "update-index", "--chmod=+x", child if case == "new_mode" else document)
        git(root, "-c", "user.name=Unit", "-c", "user.email=unit@example.invalid",
            "commit", "-qm", "candidate")
        if case in {"new_mode", "doc_mode"}:
            path = child if case == "new_mode" else document
            self.assertTrue(git(root, "ls-tree", "HEAD", "--", path).startswith("100755 blob "))
        return measured_head, git(root, "rev-parse", "HEAD").strip()

    def test_exact_html_and_document_changes_are_independently_accepted(self) -> None:
        for case in ("both", "html_only", "doc_only"):
            with self.subTest(case=case), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary).resolve()
                measured, current = self.fixture(root, case)
                result = _verified_reuse_context(root, measured, git_query=None, allow_test_changes=True)
                if not isinstance(result, reuse.SourceReuseContext):
                    raise AssertionError("source reuse context differs")
                self.assertEqual((result.measured_head, result.eligible_head), (measured, current))
                self.assertEqual(result.artifact_equivalence, case != "doc_only")

    def test_unknown_html_document_membership_and_mode_are_rejected(self) -> None:
        cases = ("parent_only", "child_only", "bad_cfg", "wrong_module", "duplicate", "parent_body",
                 "bad_child", "doc_extra", "unknown_add", "unknown_remove", "new_mode", "doc_mode",
                 "existing_child")
        for case in cases:
            with self.subTest(case=case), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary).resolve()
                measured, _ = self.fixture(root, case)
                messages = {"new_mode": "HTML test membership or mode differs",
                            "doc_mode": "release document delta differs"}
                rejection = (self.assertRaisesRegex(ValueError, messages[case]) if case in messages
                             else self.assertRaises(ValueError))
                with rejection:
                    _verified_reuse_context(root, measured, git_query=None, allow_test_changes=True)
