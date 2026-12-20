from __future__ import annotations

import subprocess
from collections.abc import Sequence
from pathlib import Path
from performance_test_bindings import patch_evidence
from performance_gate_fixture import JsonObject
from proof_performance_evidence_test_fixture import PerformanceEvidenceTestFixture
from performance_gate_fixture import gate


class PerformanceEvidenceTestV3CacheOnlyChangeCases(PerformanceEvidenceTestFixture):
    def test_v3_cache_only_change_preserves_each_checkout_identity(self) -> None:
        repository = Path(__file__).resolve().parents[2]
        old = subprocess.run(
            ["git", "-C", str(repository), "show",
             "b9cf37535ba374b62fee4e889f9c58f58f1ab8dc:scripts/release/produce_html_performance_evidence.py"],
            check=True, capture_output=True, text=True,
        ).stdout
        lifecycle = ('    lifecycle = output.parent / f"{output.name}.lifecycle"\n'
                     '    gate.require(not lifecycle.exists(), "fresh measurement lifecycle output required")\n'
                     '    git_query = _make_git_query(lifecycle)\n')
        start = old.index("def produce(")
        prefix, body = old[:start], old[start:]
        self.assertEqual(body.count(lifecycle), 1)
        old_call = "resume_batch.resolve(), root, fixed_epoch=fixed_epoch,"
        self.assertEqual(body.count(old_call), 1)
        body = body.replace(lifecycle, "", 1).replace(
            old_call, "resume_batch.resolve(), root, fixed_epoch=fixed_epoch, git_query=git_query,", 1)
        anchor = "    if resume_batch is not None:\n"
        self.assertEqual(body.count(anchor), 1)
        current = prefix + body.replace(anchor, lifecycle + anchor, 1)
        script = self.root / "scripts/release/produce_html_performance_evidence.py"
        script.parent.mkdir(parents=True, exist_ok=True)

        script.write_text(old, encoding="utf8")
        previous = self._program_checkout(self.root, "old collector")
        script.write_text(current, encoding="utf8")
        live = self._program_checkout(self.root, "cache wiring")
        old_records = gate._v3_live_programs(self.root, previous)
        live_records = gate._v3_live_programs(self.root, live)
        name = "scripts/release/produce_html_performance_evidence.py"
        self.assertNotEqual(old_records[name], live_records[name])
        self.assertEqual(gate._v3_program_source(self.root, {"programSource": previous},
                         [{"liveCheckout": live}], git_query=None), old_records)
        self.assertEqual(gate._v3_live_programs(self.root, live)[name], live_records[name])

        script.write_text(current.replace("batch_deadline = _batch_deadline(",
                                          "batch_deadline = changed_deadline(", 1), encoding="utf8")
        changed = self._program_checkout(self.root, "changed policy")
        with self.assertRaises(ValueError):
            gate._v3_program_source(self.root, {"programSource": previous},
                                    [{"liveCheckout": changed}], git_query=None)

    def test_program_authentication_cache_does_not_cross_policy_modes(self) -> None:
        fixed: JsonObject = {"programSource": {"head": "a" * 40}}
        endpoint: JsonObject = {"liveCheckout": {"head": "b" * 40}}
        records = {"scripts/fixture.py": ("c" * 64, 1)}
        def authenticate(*_args: object, **kwargs: object) -> tuple[tuple[str, str, int], ...]:
            if kwargs.get("memory_policy_version") != "html-memory-v3":
                raise ValueError("legacy program differs")
            return (("scripts/fixture.py", "c" * 64, 1),)
        for modes in (("html-memory-v3", None), (None, "html-memory-v3")):
            def query(_root: Path, _args: Sequence[str], _input: bytes | None, _text: bool) -> str | bytes:
                raise AssertionError("mock authentication must own Git reads")
            with self.subTest(modes=modes), \
                 patch_evidence(gate, "_v3_live_programs", return_value=records), \
                 patch_evidence(gate, "_v3_authenticate_programs", side_effect=authenticate) as validator:
                for mode in modes:
                    if mode is None:
                        with self.assertRaisesRegex(ValueError, "legacy program differs"):
                            gate._v3_program_source(self.root, fixed, [endpoint], git_query=query)
                    else:
                        self.assertEqual(gate._v3_program_source(
                            self.root, fixed, [endpoint], git_query=query,
                            memory_policy_version=mode), records)
                self.assertEqual(gate._v3_program_source(
                    self.root, fixed, [endpoint], git_query=query,
                    memory_policy_version="html-memory-v3"), records)
                self.assertEqual(validator.call_count, 2)

    def test_program_authentication_cache_separates_v3_and_v4(self) -> None:
        fixed: JsonObject = {"programSource": {"head": "a" * 40}}
        endpoint: JsonObject = {"liveCheckout": {"head": "b" * 40}}
        records = {"scripts/fixture.py": ("c" * 64, 1)}
        def authenticate(*_args: object, **kwargs: object) -> tuple[tuple[str, str, int], ...]:
            if kwargs.get("memory_policy_version") != "html-memory-v4":
                raise ValueError("v3 endpoint differs")
            return (("scripts/fixture.py", "c" * 64, 1),)
        for modes in (("html-memory-v3", "html-memory-v4"), ("html-memory-v4", "html-memory-v3")):
            def query(_root: Path, _args: Sequence[str], _input: bytes | None, _text: bool) -> str | bytes:
                raise AssertionError("mock authentication must own Git reads")
            with self.subTest(modes=modes), \
                 patch_evidence(gate, "_v3_live_programs", return_value=records), \
                 patch_evidence(gate, "_v3_authenticate_programs", side_effect=authenticate) as validator:
                for mode in modes:
                    if mode == "html-memory-v3":
                        with self.assertRaisesRegex(ValueError, "v3 endpoint differs"):
                            gate._v3_program_source(self.root, fixed, [endpoint], git_query=query,
                                                    memory_policy_version=mode)
                    else:
                        self.assertEqual(gate._v3_program_source(
                            self.root, fixed, [endpoint], git_query=query, memory_policy_version=mode), records)
                self.assertEqual(gate._v3_program_source(
                    self.root, fixed, [endpoint], git_query=query, memory_policy_version="html-memory-v4"), records)
                self.assertEqual(validator.call_count, 2)
