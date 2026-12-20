from __future__ import annotations

import platform
import subprocess
from unittest.mock import patch
from producer_runtime_sync_preflight_test_fixture import RuntimeSyncPreflightTestFixture
from producer_gate_fixture import producer


class RuntimeSyncPreflightTestLifecycleFailuresStopBeforeCases(RuntimeSyncPreflightTestFixture):
    def test_lifecycle_failures_stop_before_capacity_or_endpoint(self) -> None:
        failures: tuple[BaseException, ...] = (
            subprocess.TimeoutExpired(["just", "runtime-bundle-check"], 120),
            InterruptedError("measurement interrupted"), RuntimeError("cleanup deadline"),
        )
        for failure in failures:
            with self.subTest(failure=failure), \
                    patch.object(platform, "system", return_value="Darwin"), \
                    patch.object(platform, "machine", return_value="arm64"), \
                    patch.object(producer, "source", return_value={"head": "unit source"}), \
                    patch.object(producer, "_measurement_command", side_effect=failure), \
                    patch.object(producer, "load_capacity_binding") as capacity, \
                    patch.object(producer, "context") as endpoint:
                with self.assertRaises(type(failure)) as caught:
                    producer.produce(self.root, self.output, _allow_legacy_diagnostic=True)
                self.assertIs(caught.exception, failure)
                capacity.assert_not_called()
                endpoint.assert_not_called()
                self.assertFalse(self.output.exists())
