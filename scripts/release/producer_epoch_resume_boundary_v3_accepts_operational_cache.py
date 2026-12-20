from __future__ import annotations

import copy
import verify_html_performance_evidence as gate
from producer_epoch_resume_boundary_test_fixture import EpochResumeBoundaryTestFixture


class EpochResumeBoundaryTestV3AcceptsOperationalCacheCases(EpochResumeBoundaryTestFixture):
    def test_v3_accepts_operational_cache_and_checkout_change(self) -> None:
        live = copy.deepcopy(self.context)
        live["registry"] = {"version": 2}
        live["cache"] = {"version": 2}
        live["cacheUnion"] = {"registry": live["registry"], "target": live["cache"]}
        live["liveCheckout"] = {**self.live, "indexSha256": "8" * 64}
        self.verify(live, live)

    def test_v3_resume_accepts_distinct_fixed_and_live_heads(self) -> None:
        self.assertNotEqual(self.head, self.live_head)
        self.verify(self.context, self.context, head=self.head)
        with self.assertRaisesRegex(ValueError, "live checkout differs"):
            self.verify(self.context, self.context, head=self.head,
                        observed_live={**self.live, "head": "c" * 40})

    def test_v3_empty_resume_authenticates_origin_and_both_arms(self) -> None:
        self.attempts.clear()
        self.verify(self.context, self.context)
        candidate = self.proofs["candidate"]
        original = candidate["frozenBinary"]
        candidate["frozenBinary"] = self.pins["baseline"]
        with self.assertRaises(ValueError):
            self.verify(self.context, self.context)
        candidate["frozenBinary"] = original
        self.arms[gate.DEFAULT_BASELINE_ARM_ID]["binary_sha256"] = "0" * 64
        with self.assertRaises(ValueError):
            self.verify(self.context, self.context)

    def test_v3_rejects_input_worker_environment_source_and_arm_changes(self) -> None:
        for field in ("inputs", "systemWorkers", "workerEnvironment", "epochOrigin"):
            value = copy.deepcopy(self.context)
            if field == "inputs":
                value["inputs"] = []
            elif field == "systemWorkers":
                value["systemWorkers"] = {"unknown": {}}
            elif field == "workerEnvironment":
                value["workerEnvironment"] = {"changed": True}
            else:
                value["epochOrigin"] = {"changed": True}
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.verify(value, value)
        with self.assertRaises(ValueError):
            self.verify(self.context, self.context, head="0" * 40)
        with self.assertRaisesRegex(ValueError, "epoch source differs"):
            self.verify(self.context, self.context, source={"head": "changed"})
        self.worker_paths["baseline"].write_text("modified worker")
        with self.assertRaisesRegex(ValueError, "worker bytes differ"):
            self.verify(self.context, self.context)
        self.worker_paths["baseline"].write_text("baseline")
        self.input.write_text("changed bytes")
        with self.assertRaisesRegex(ValueError, "input bytes differs|input bytes differ"):
            self.verify(self.context, self.context)
        self.input.write_text("fixture")
        self.arms[gate.DEFAULT_BASELINE_ARM_ID]["binary_sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "worker arm differs"):
            self.verify(self.context, self.context)
