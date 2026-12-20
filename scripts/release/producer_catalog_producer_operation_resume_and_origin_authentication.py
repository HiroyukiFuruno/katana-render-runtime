from __future__ import annotations

import os
import platform
import time
import tempfile
from pathlib import Path
from unittest.mock import ANY
from unittest.mock import Mock
from unittest.mock import patch
from html_performance_memory_policy import CURRENT_ACCEPTANCE_POLICY_VERSION
import produce_html_performance_evidence as typed_producer
import html_performance_host_load_validation as load_validation
import html_performance_remote_evidence as remote_evidence
from producer_catalog_producer_operation_test_fixture import CatalogProducerOperationTestFixture
from producer_gate_fixture import producer


class CatalogProducerOperationTestResumeAndOriginAuthenticationCases(CatalogProducerOperationTestFixture):
    def test_resume_and_origin_authentication_share_git_transaction(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            output = root / "tmp/output"
            batch = root / "tmp/closed"
            origin: typed_producer.FixedEpochContextInput = {
                "directory": root / "origin", "manifest_sha256": "a" * 64,
                "artifact_path": "candidate.json", "artifact_sha256": "b" * 64,
                "head": "c" * 40, "workers": {},
            }
            query = Mock()
            marker = ValueError("origin reached")
            initial_lock_value = "preserve-before-resume"
            with (patch.dict(os.environ, {"GIT_OPTIONAL_LOCKS": initial_lock_value}),
                  patch.object(platform, "system", return_value="Darwin"),
                  patch.object(platform, "machine", return_value="arm64"),
                  patch.object(load_validation, "require_current_cpu_observer_sources"),
                  patch.object(producer, "_make_git_query", return_value=query) as make_query,
                  patch.object(producer, "load_closed_batch", return_value=({}, Mock(), [])) as load,
                  patch.object(producer, "_require_cpu_busy_resume"),
                  patch.object(producer, "load_catalog_conditions", return_value=([], None, None, None)),
                  patch.object(remote_evidence, "validate_fixed_epoch_candidate_origin", side_effect=marker) as verify):
                def authenticate(*_args: object, **_kwargs: object) -> tuple[dict[str, object], Mock, list[object]]:
                    self.assertEqual(os.environ["GIT_OPTIONAL_LOCKS"], initial_lock_value)
                    return {"completeConditionIds": []}, Mock(), []

                load.side_effect = authenticate
                with self.assertRaises(ValueError) as caught:
                    producer.produce(root, output, catalog_manifest_path=root / "catalog",
                                     resume_batch=batch, fixed_epoch=origin)
            self.assertIs(caught.exception, marker)
            make_query.assert_called_once_with(root / "tmp/output.lifecycle", scratch_root=root / "tmp")
            load.assert_called_once_with(batch.resolve(), root, fixed_epoch=origin, git_query=query,
                                     memory_policy_version=CURRENT_ACCEPTANCE_POLICY_VERSION,
                                         accepted_condition_ids_sink=ANY)
            self.assertIs(verify.call_args.kwargs["git_query"], query)

    def test_resume_budget_starts_once_after_closed_batch_validation(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            origin: typed_producer.FixedEpochContextInput = {
                "directory": root / "origin", "manifest_sha256": "a" * 64,
                "artifact_path": "candidate.json", "artifact_sha256": "b" * 64,
                "head": "c" * 40, "workers": {},
            }
            clock = [100.0]
            events: list[str] = []
            deadline = producer._batch_deadline
            marker = ValueError("origin reached")

            def load(*_args: object, **_kwargs: object) -> tuple[dict[str, object], Mock, list[object]]:
                events.append("closed")
                clock[0] += producer.BATCH_WORK_BUDGET_SECONDS + 30
                return {"completeConditionIds": []}, Mock(), []

            def cpu(*_args: object) -> None:
                events.append("cpu")
                clock[0] += 10

            def catalog(*_args: object) -> tuple[list[object], None, None, None]:
                events.append("catalog")
                clock[0] += 30
                return [], None, None, None

            def start_budget(started: float, enabled: bool, selected_count: int) -> float | None:
                events.append("deadline")
                return deadline(started, enabled, selected_count)

            with (patch.object(platform, "system", return_value="Darwin"),
                  patch.object(platform, "machine", return_value="arm64"),
                  patch.object(load_validation, "require_current_cpu_observer_sources"),
                  patch.object(producer, "_make_git_query", return_value=Mock()),
                  patch.object(time, "monotonic", side_effect=lambda: clock[0]),
                  patch.object(producer, "load_closed_batch", side_effect=load),
                  patch.object(producer, "_require_cpu_busy_resume", side_effect=cpu),
                  patch.object(producer, "_batch_deadline", side_effect=start_budget) as start,
                  patch.object(producer, "load_catalog_conditions", side_effect=catalog),
                  patch.object(remote_evidence, "validate_fixed_epoch_candidate_origin", side_effect=marker)):
                with self.assertRaises(ValueError) as caught:
                    producer.produce(root, root / "tmp/output", catalog_manifest_path=root / "catalog",
                                     resume_batch=root / "closed", fixed_epoch=origin)
                self.assertIs(caught.exception, marker)
                self.assertEqual(events, ["closed", "cpu", "catalog", "deadline"])
                start.assert_called_once_with(1340.0, True, 0)
                limit = deadline(1340.0, True, 0)
                clock[0] = 2539.0
                producer._require_batch_budget(limit)
                clock[0] = 2540.0
                with self.assertRaises(producer.BatchBudgetExhausted):
                    producer._require_batch_budget(limit)
