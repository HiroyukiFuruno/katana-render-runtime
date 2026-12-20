from __future__ import annotations

import subprocess
from collections.abc import Sequence
from pathlib import Path
from performance_test_bindings import patch_evidence
from performance_gate_fixture import JsonObject
from proof_performance_evidence_test_fixture import PerformanceEvidenceTestFixture
from performance_gate_fixture import gate


class PerformanceEvidenceTestV3ProgramComparisonAllowsCases(PerformanceEvidenceTestFixture):
    def test_v3_program_comparison_allows_only_release_gate_contents(self) -> None:
        from html_performance_source_reuse import RELEASE_ONLY_PROGRAMS

        names = sorted(RELEASE_ONLY_PROGRAMS)
        names.append("scripts/release/worker.py")
        old = {name: ("a" * 64, 1) for name in names}
        changed = {name: (("b" * 64, 1) if name in RELEASE_ONLY_PROGRAMS else value)
                   for name, value in old.items()}
        tree = b"".join(f"100644 blob abc\t{name}\0".encode() for name in names)
        fixed: JsonObject = {"programSource": {"head": "old"}}
        endpoint: JsonObject = {"liveCheckout": {"head": "new"}}
        with (patch_evidence(gate, "_v3_live_programs", side_effect=[old, changed]),
              patch_evidence(gate, "committed_records", side_effect=[old, changed]),
              patch_evidence(gate, "_git_output", return_value=tree)):
            self.assertEqual(gate._v3_program_source(self.root, fixed, [endpoint], git_query=None), old)
        cases = [("worker", names[-1])] + [
            (mutation, name) for mutation in ("missing", "mode", "forged") for name in names[:-1]
        ]
        for mutation, name in cases:
            live = dict(changed)
            committed = dict(changed)
            live_tree = tree
            if mutation == "worker":
                live[name] = ("c" * 64, 1)
            elif mutation == "missing":
                live.pop(name)
            elif mutation == "mode":
                live_tree = tree.replace(f"100644 blob abc\t{name}".encode(),
                                         f"100755 blob abc\t{name}".encode())
            else:
                committed[name] = ("c" * 64, 1)
            with (self.subTest(mutation=mutation, name=name),
                  patch_evidence(gate, "_v3_live_programs", side_effect=[old, live]),
                  patch_evidence(gate, "committed_records", side_effect=[old, committed]),
                  patch_evidence(gate, "_git_output", side_effect=[tree, live_tree]),
                  self.assertRaises(ValueError)):
                gate._v3_program_source(self.root, fixed, [endpoint], git_query=None)

    def test_v3_program_cache_is_scoped_to_query_root_and_committed_identity(self) -> None:
        script = self.root / "scripts/release/worker.py"
        script.parent.mkdir(parents=True, exist_ok=True)
        script.write_text("worker\n")

        fixed_checkout = self._program_checkout(self.root, "program", mode_path=script)
        self.assertTrue(gate.git(self.root, "ls-tree", "HEAD", "--", str(script)).startswith("100644 blob "))
        fixed: JsonObject = {"programSource": fixed_checkout}
        endpoint: JsonObject = {"liveCheckout": fixed_checkout}
        calls: list[tuple[str, ...]] = []

        def query(root: Path, args: Sequence[str], input_bytes: bytes | None, text: bool) -> str | bytes:
            calls.append(tuple(args))
            output = subprocess.run(["git", "-C", str(root), *args], input=input_bytes,
                                    capture_output=True, check=True).stdout
            return output.decode() if text else output

        first = gate._v3_program_source(self.root, fixed, [endpoint], git_query=query)
        first_count = len(calls)
        self.assertGreater(first_count, 0)
        first.clear()
        second = gate._v3_program_source(self.root, fixed, [endpoint], git_query=query)
        self.assertTrue(second)
        self.assertEqual(len(calls), first_count)

        def second_query(root: Path, args: Sequence[str], input_bytes: bytes | None, text: bool) -> str | bytes:
            return query(root, args, input_bytes, text)

        gate._v3_program_source(self.root, fixed, [endpoint], git_query=second_query)
        self.assertGreater(len(calls), first_count)
        previous_count = len(calls)
        clone = Path(self.temp.name).resolve() / "other"
        subprocess.run(["git", "clone", "-q", str(self.root), str(clone)], check=True)
        clone_checkout = self._program_checkout(clone)
        gate._v3_program_source(clone, {"programSource": clone_checkout},
                                [{"liveCheckout": clone_checkout}], git_query=query)
        self.assertGreater(len(calls), previous_count)

        symbolic_branch = gate.git(self.root, "symbolic-ref", "--short", "HEAD").strip()
        self.assertTrue(symbolic_branch)

        def reject_symbolic_heads() -> None:
            for symbolic_head in ("HEAD", symbolic_branch):
                symbolic = {**fixed_checkout, "head": symbolic_head}
                before_count = len(calls)
                with self.subTest(symbolic_head=symbolic_head, position="fixed"):
                    with self.assertRaisesRegex(ValueError, "live checkout HEAD differs"):
                        gate._v3_program_source(self.root, {"programSource": symbolic}, [endpoint], git_query=query)
                with self.subTest(symbolic_head=symbolic_head, position="endpoint"):
                    with self.assertRaisesRegex(ValueError, "live checkout HEAD differs"):
                        gate._v3_program_source(self.root, fixed, [{"liveCheckout": symbolic}], git_query=query)
                self.assertEqual(len(calls), before_count)

        reject_symbolic_heads()
        script.write_text("different worker\n")
        changed_checkout = self._program_checkout(self.root, "different bytes")
        reject_symbolic_heads()
        with self.assertRaises(ValueError):
            gate._v3_program_source(self.root, fixed, [{"liveCheckout": changed_checkout}], git_query=query)
        script.write_text("worker\n")
        changed_checkout = self._program_checkout(self.root, "different mode", mode_path=script, executable=True)
        self.assertTrue(gate.git(self.root, "ls-tree", "HEAD", "--", str(script)).startswith("100755 blob "))
        with self.assertRaises(ValueError):
            gate._v3_program_source(self.root, fixed, [{"liveCheckout": changed_checkout}], git_query=query)
        (script.parent / "unknown.py").write_text("unknown\n")
        changed_checkout = self._program_checkout(self.root, "different membership", mode_path=script)
        with self.assertRaises(ValueError):
            gate._v3_program_source(self.root, fixed, [{"liveCheckout": changed_checkout}], git_query=query)
