from __future__ import annotations

import subprocess
from pathlib import Path
from proof_performance_evidence_test_fixture import PerformanceEvidenceTestFixture
from performance_gate_fixture import gate


class PerformanceEvidenceTestV3ProgramHistoryAcceptsCases(PerformanceEvidenceTestFixture):
    def test_v3_program_history_accepts_reviewed_old_and_current_endpoints(self) -> None:
        repository = Path(__file__).resolve().parents[2]
        old_head = "b9cf37535ba374b62fee4e889f9c58f58f1ab8dc"
        historical_head = "5de8ddd363d28444e63b998b46c33324495f53bf"
        later_historical_head = "76fecb70be64b11341d5232d92a08a351b2f726a"
        reviewed_current_head = "7d8c4c0ed9bb6ea4fb0efe3f0ab232db40a9976c"
        names = ("html_performance_source_reuse.py", "html_performance_epoch_reuse.py",
                 "html_performance_host_load_validation.py", "html_performance_host_load_validation_test.py",
                 "produce_html_performance_evidence.py", "produce_html_performance_evidence_test.py",
                 "verify_html_performance_evidence.py", "verify_html_performance_evidence_test.py")
        paths = ["scripts/release/" + name for name in names]
        def write_revision(revision: str | None) -> None:
            for name in paths:
                source = (repository / name).read_bytes() if revision is None else subprocess.run(
                    ["git", "-C", str(repository), "show", revision + ":" + name],
                    check=True, capture_output=True).stdout
                destination = self.root / name
                destination.parent.mkdir(parents=True, exist_ok=True)
                destination.write_bytes(source)

        write_revision(old_head)
        fixed = self._program_checkout(self.root, "fixed epoch")
        write_revision(historical_head)
        historical = self._program_checkout(self.root, "historical endpoint")
        write_revision(later_historical_head)
        later_historical = self._program_checkout(self.root, "later historical endpoint")
        write_revision(reviewed_current_head)
        verifier = self.root / "scripts/release/verify_html_performance_evidence.py"
        verifier.write_bytes(self._historical_lock_verifier(repository))
        current = self._program_checkout(self.root, "reviewed current endpoint")
        expected = gate._v3_live_programs(self.root, fixed)
        result = gate._v3_program_source(self.root, {"programSource": fixed},
                                         [{"liveCheckout": historical}, {"liveCheckout": later_historical},
                                          {"liveCheckout": current}],
                                         git_query=None)
        self.assertEqual(result, expected)
        write_revision(None)
        verifier.write_bytes((repository / "scripts/release/verify_html_performance_evidence.py").read_bytes())
        unreviewed_current = self._program_checkout(self.root, "unreviewed v2 current endpoint")
        with self.assertRaisesRegex(ValueError, "live measurement program differs"):
            gate._v3_program_source(self.root, {"programSource": fixed},
                                    [{"liveCheckout": unreviewed_current}], git_query=None)
        verifier.write_bytes(verifier.read_bytes() + b"\n# unknown byte\n")
        altered = self._program_checkout(self.root, "unreviewed endpoint")
        with self.assertRaisesRegex(ValueError, "live measurement program differs"):
            gate._v3_program_source(self.root, {"programSource": fixed},
                                    [{"liveCheckout": historical}, {"liveCheckout": altered}],
                                    git_query=None)

    def test_v3_current_lock_format_cohort_preserves_actual_identity(self) -> None:
        repository = Path(__file__).resolve().parents[2]
        reviewed_current_head = "e1bc9abde2507fdbd6cee7cd66306506aa7b4399"
        paths = ("scripts/drawio/candidate-svg-rasterize.ts",
                 "scripts/release/html_performance_epoch_reuse.py",
                 "scripts/release/html_performance_epoch_reuse_test.py",
                 "scripts/release/html_performance_source_reuse.py",
                 "scripts/release/html_performance_source_reuse_test.py",
                 "scripts/release/verify_html_performance_evidence.py",
                 "scripts/release/verify_html_performance_evidence_test.py")
        for name in paths:
            target = self.root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(subprocess.run(["git", "-C", str(repository), "show", "a476765c:" + name],
                                              check=True, capture_output=True).stdout)
        fixed = self._program_checkout(self.root, "current-lock baseline")
        for name in paths:
            (self.root / name).write_bytes(subprocess.run(
                ["git", "-C", str(repository), "show", reviewed_current_head + ":" + name],
                check=True, capture_output=True,
            ).stdout)
        current = self._program_checkout(self.root, "current-lock reviewed historical format")
        self.assertEqual(gate._v3_program_source(self.root, {"programSource": fixed},
                         [{"liveCheckout": current}], git_query=None),
                         gate._v3_live_programs(self.root, fixed))
        for name in paths:
            (self.root / name).write_bytes((repository / name).read_bytes())
        unreviewed_current = self._program_checkout(self.root, "current-lock unreviewed v2 format")
        with self.assertRaisesRegex(ValueError, "live measurement program differs"):
            gate._v3_program_source(self.root, {"programSource": fixed},
                                    [{"liveCheckout": unreviewed_current}], git_query=None)
