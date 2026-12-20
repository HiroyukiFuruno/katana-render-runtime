from __future__ import annotations

import hashlib
import subprocess
import tempfile
import unittest
from collections.abc import Sequence
from pathlib import Path
from unittest.mock import patch

import html_performance_source_reuse as reuse
from html_performance_source_reuse import validate_reuse_source
from verify_html_performance_evidence import committed_records
from source_reuse_cases_git_fixture import git


class SourceMembershipTest(unittest.TestCase):
    def test_svg_provenance_cohort_is_exact_and_keeps_licenses_and_inventory(self) -> None:
        repository = Path(__file__).resolve().parents[2]
        base = reuse.SAME_BINARY_REVIEWED_BASE
        measured = committed_records(repository, base)
        tree = subprocess.check_output(["git", "-C", str(repository), "ls-tree", "-r", "-z", base])
        modes = reuse._modes(tree)
        current = dict(measured)
        prefix = "crates/katana-render-runtime/vendor/svg-engine/"
        current[prefix + "PROVENANCE.json"] = (
            "07c779270618a9c2d0133367f247abf09bf2227b83b8af8bca3e64bc1fa9e145", 28884)
        current[prefix + "usvg/writer.rs"] = (
            "c73e39790272815346f2640bf582e17e0768db002da2b54f0c74f8c6e19f88ec", 60490)
        current[prefix + "resvg/filter/component_transfer.rs"] = (
            "734564bd09c8a77fae2f04104bcaeee6117e329ccb8bfa3040ae91829500857b", 2373)
        program = "scripts/runtime-assets/svg-engine-provenance.ts"
        current[program] = ("f57f6244c0b4557592b0a2b2eaca20ca0906d27deff4c20796e6025b9def57a5", 5233)
        self.assertTrue(reuse.reviewed_svg_provenance_change(measured, current, modes, modes))
        for path in (prefix + "PROVENANCE.json", prefix + "usvg/writer.rs",
                     prefix + "resvg/filter/component_transfer.rs", prefix + "LICENSE-MIT",
                     prefix + "README.md", program):
            with self.subTest(path=path):
                changed = {**current, path: ("0" * 64, current[path][1])}
                self.assertFalse(reuse.reviewed_svg_provenance_change(measured, changed, modes, modes))
                self.assertFalse(reuse.reviewed_svg_provenance_change(
                    measured, current, modes, {**modes, path: "100755"}))
        added = {**current, prefix + "usvg/unknown.rs": ("0" * 64, 1)}
        self.assertFalse(reuse.reviewed_svg_provenance_change(measured, added, modes, modes))

    def test_test_only_cohort_requires_exact_records_modes_and_anchors(self) -> None:
        root = Path(__file__).resolve().parents[2]
        head = "d5ca9a64"
        target = "faf85d7c12770fb41154ce548347de5c408025d7"
        names = git(root, "diff", "--name-only", head, target, "--", "crates").splitlines()
        self.assertEqual(len(names), 20)
        measured = committed_records(root, head)
        tree = subprocess.check_output(["git", "-C", str(root), "ls-tree", "-r", "-z", head])
        old_modes = reuse._modes(tree)
        target_tree = subprocess.check_output(["git", "-C", str(root), "ls-tree", "-r", "-z", target])
        target_modes = reuse._modes(target_tree)
        current, new_modes = dict(measured), dict(old_modes)
        for name in names:
            data = subprocess.check_output(["git", "-C", str(root), "show", target + ":" + name])
            current[name] = (hashlib.sha256(data).hexdigest(), len(data))
            new_modes[name] = target_modes[name]
        cached: dict[str, bytes] = {}
        def git_bytes(args: Sequence[str]) -> bytes:
            if args[1] not in cached:
                cached[args[1]] = subprocess.check_output(["git", "-C", str(root), *args])
            return cached[args[1]]
        def check(records: reuse.Records, modes: dict[str, str], *, allow: bool = True) -> tuple[set[str], set[str]]:
            return reuse._specific_source_changes(root, head, records, measured, old_modes, modes,
                                                  git_bytes, allow_test_changes=allow)
        target_cache: dict[str, bytes] = {}
        def target_bytes(path: Path) -> bytes:
            name = str(path.relative_to(root))
            if name not in target_cache:
                target_cache[name] = subprocess.check_output(["git", "-C", str(root), "show", target + ":" + name])
            return target_cache[name]
        with patch.object(Path, "read_bytes", autospec=True, side_effect=target_bytes):
            approved, added = check(current, new_modes)
            self.assertEqual(approved, set(names))
            self.assertEqual(added, set(names) - measured.keys())
            self.assertEqual(len(added), 7)
            with self.assertRaises(ValueError):
                check(current, new_modes, allow=False)
            for name in names:
                with self.subTest(path=name):
                    with self.assertRaises(ValueError):
                        check({**current, name: ("0" * 64, current[name][1])}, new_modes)
                    with self.assertRaises(ValueError):
                        check(current, {**new_modes, name: "100755"})
                    missing = dict(current)
                    missing.pop(name)
                    with self.assertRaises(ValueError):
                        check(missing, new_modes)
            anchor = "crates/kdr-linter/src/bin/mathjax_consumer_facts.rs"
            with self.assertRaises(ValueError):
                check({**current, anchor: ("0" * 64, current[anchor][1])}, new_modes)
            with self.assertRaises(ValueError):
                check(current, {**new_modes, anchor: "100755"})

    def test_artifact_candidate_requires_test_connections_and_rejects_worker_changes(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            parent = reuse.TEST_PARENT
            test = reuse.TEST_ROOT + "svg_engine_text_layout_spacing_tests.rs"
            sources = {
                parent: '#[cfg(test)]\n#[path = "svg_engine_parser_boundary_tests.rs"]\nmod parser_boundary_tests;\n'
                        '#[cfg(test)]\n#[path = "svg_engine_filter_parser_model_tests.rs"]\nmod filter_parser_model_tests;\n',
                test: "old test",
                reuse.TEST_ROOT + "svg_engine_filter_parser_model_tests.rs": '#[path = "svg_engine_filter_parser_boundary_tests.rs"]\nmod parser_boundary_tests;',
                reuse.TEST_ROOT + "svg_engine_text_model_tests.rs": '#[path = "svg_engine_text_layout_matrix_tests.rs"]\nmod layout_matrix_tests;',
                reuse.TEST_ROOT + "svg_engine_text_layout_matrix_tests.rs": '#[path = "svg_engine_text_layout_spacing_tests.rs"]\nmod spacing_tests;',
                "crates/katana-render-runtime/vendor/svg-engine/usvg/tree/text.rs": '#[cfg(test)]\ncrate::svg_engine::owned_svg_model_tests!("../../../../src/svg_engine_text_model_tests.rs");',
                reuse.TEST_ROOT + "lib.rs": "root lib",
                "crates/katana-render-runtime/vendor/svg-engine/usvg/lib.rs": "usvg lib",
                "crates/katana-render-runtime/vendor/svg-engine/usvg/tree/mod.rs": "tree mod",
                "scripts/release/worker.py": "worker",
            }
            current = {**sources, parent: sources[parent] + reuse.TEST_LOGGER, test: "new test"}
            def record(value: str) -> tuple[str, int]:
                raw = value.encode()
                return hashlib.sha256(raw).hexdigest(), len(raw)
            for path, value in current.items():
                target = root / path
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(value)
            tree = b"".join(b"100644 blob abc\t" + path.encode() + b"\0" for path in current)
            def text(args: Sequence[str]) -> str:
                if args[0] == "show":
                    return sources[parent]
                return "old" if args[0] == "merge-base" else "new" if args[0] == "rev-parse" else ""
            old_records = {path: record(value) for path, value in sources.items()}
            current_records = {path: record(value) for path, value in current.items()}
            def validate(records: reuse.Records, allow: bool) -> reuse.SourceReuseContext:
                return validate_reuse_source(root, "old", records, old_records, text,
                                             lambda _args: tree, allow_test_changes=allow)
            anchor_paths = (set(sources) - {parent, test, "scripts/release/worker.py"})
            anchors = {path: record(sources[path])[0] for path in anchor_paths}
            with patch.object(reuse, "TEST_ANCHOR_SHA", anchors), \
                 patch.object(reuse, "TEST_PARENT_SHA", {record(sources[parent])[0]}):
                self.assertTrue(validate(current_records, True).artifact_equivalence)
                with self.assertRaises(ValueError):
                    validate(current_records, False)
                worker = root / "scripts/release/worker.py"
                worker.write_text("changed")
                changed = {**current_records, "scripts/release/worker.py": record("changed")}
                with self.assertRaises(ValueError):
                    validate(changed, True)
                worker.write_text("worker")
                for injected in ("production change", '/* #[cfg(test)] mod fake; */',
                                 'const FAKE: &str = "#[cfg(test)] mod fake;";'):
                    mutated = current[parent] + injected
                    (root / parent).write_text(mutated)
                    changed = {**current_records, parent: record(mutated)}
                    with self.subTest(injected=injected), self.assertRaises(ValueError):
                        validate(changed, True)
                (root / parent).write_text(current[parent])
                for forged in ("// " + sources[parent], sources[parent].replace("#[cfg(test)]\n", "")):
                    old_records[parent] = record(forged)
                    with self.subTest(forged=forged), self.assertRaises(ValueError):
                        validate(current_records, True)
