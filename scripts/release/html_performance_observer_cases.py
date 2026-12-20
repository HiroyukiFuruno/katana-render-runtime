"""CPU観測の事前検証と履歴の受入条件。"""
from __future__ import annotations

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import html_performance_host_load_validation as host
import html_performance_host_load as observer
import verify_html_performance_evidence as gate


class CurrentHostLoadPreflightTest(unittest.TestCase):
    def write_sources(self, root: Path, producer_content: bytes) -> tuple[Path, Path, Path]:
        producer = root / host.PRODUCER
        adapter = root / host.ADAPTER
        freeze_helper = root / host.FREEZE_HELPER
        producer.parent.mkdir(parents=True)
        producer.write_bytes(producer_content)
        adapter.write_bytes(b"reviewed-adapter")
        freeze_helper.write_bytes(b"reviewed-freeze")
        return producer, adapter, freeze_helper

    def test_previous_current_cpu_producer_is_historical_and_unknown_is_rejected(self) -> None:
        previous_versions = (
            "d85831696766a9087f9c589c2bc3a545ce918e40d7d79094ee769824f236dc4e",
            "903e06b4a0667eba4a4009accafc3b0adb14cc68db087aeb07a3369b0478a4a2",
            "213afcfcf895ee1f048564e70d10668187e0829eee49cbb3fbdc384648777e1b",
            "43d967863089f9c2267326f2dde177db898861d1c0634f2e951eda7b212cbbff",
            "b8e3fdbc94a9f397051a1268060efb1f0ffe1604e2f0adda0f89afa779bdb359",
            "a2b967f5b5ce92ec9ed3c6fcc066f68f3e4ae25db1d43de3948a3b9f7786e816",
            "5b5c62c6ec147f0ed9a541c6eb9d07a883cb3ad90d75eb71bc5b6d8f7750e08c",
            "490233a4797d9690f7393000cfeda1ceb4d806e1a7df2c588bbb300d8cc1dae5",
            "d4d85ae7e2120e3720ef31afe6a7228011385d0267ec770060e68f606e21388e",
            "6c4f667253690df1e7c703287eec97ed750bfe69fdaeeb65483e33445a1f9524",
            "d64a50f10dc9aa73617483e24ef20de218abca396f240f6466a635cf8135daaa",
            "e702057273d2523f2cd077a3d3dd01cf8decd412c117dad6aae6a2de29f6a136",
        )
        for previous in previous_versions:
            with self.subTest(previous=previous):
                self.assertIn(previous, host.HISTORICAL_CPU_PRODUCER_SHA256)
                self.assertNotEqual(previous, host.CPU_PRODUCER_SHA256)
                records = {host.PRODUCER: (previous, 1), host.ADAPTER: (host.CPU_ADAPTER_SHA256, 1)}
                self.assertEqual(host._method(records), "cpu-busy")
        records = {host.PRODUCER: ("0" * 64, 1), host.ADAPTER: (host.CPU_ADAPTER_SHA256, 1)}
        with self.assertRaisesRegex(ValueError, "unreviewed"):
            host._method(records)

    def test_historical_cpu_producer_requires_reviewed_adapter(self) -> None:
        historical = "b51d9b4db9459202da0828fcab217ca5760aa7deeb3ee55d2e01448c4df33fe5"
        records = {host.PRODUCER: (historical, 1), host.ADAPTER: (host.CPU_ADAPTER_SHA256, 1)}
        self.assertEqual(host._method(records), "cpu-busy")
        records[host.ADAPTER] = ("0" * 64, 1)
        with self.assertRaisesRegex(ValueError, "unreviewed"):
            host._method(records)

    def test_historical_frozen_producer_still_requires_reviewed_freeze_helper(self) -> None:
        for previous in (
            "9ba41f12d73e0e9afaab9ca3d6f94d3c25860fb6bffae6e24fffb6841fae6b5a",
            "e22d240c16cfe3650e340472709f7a9e6fa1b6470c2ef898f4e523e41e135f20",
        ):
            with self.subTest(producer=previous):
                records = {
                    host.PRODUCER: (previous, 1),
                    host.ADAPTER: (host.CPU_ADAPTER_SHA256, 1),
                    host.FREEZE_HELPER: (host.FREEZE_HELPER_SHA256, 1),
                }
                self.assertEqual(host._method(records), "cpu-busy")
                for source in (host.ADAPTER, host.FREEZE_HELPER):
                    modified = {**records, source: ("0" * 64, 1)}
                    with self.assertRaisesRegex(ValueError, "unreviewed"):
                        host._method(modified)

    def test_historical_cpu_producer_is_not_a_current_observer(self) -> None:
        with TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            producer, adapter, _ = self.write_sources(root, b"historical-cpu-producer")
            with patch.multiple(host, HISTORICAL_CPU_PRODUCER_SHA256=frozenset({gate.sha256(producer)}),
                                CPU_ADAPTER_SHA256=gate.sha256(adapter)):
                with self.assertRaisesRegex(ValueError, "not the CPU observer"):
                    host.require_current_cpu_observer_sources(root)

    def test_cpu_ratio_excludes_idle_iowait_and_duplicate_guest(self) -> None:
        self.assertAlmostEqual(observer.ratio_from_times({"user": 30.0, "system": 10.0,
                                                        "idle": 50.0, "iowait": 10.0,
                                                        "guest": 4.0, "guest_nice": 1.0}), 0.4)

    def test_cpu_ratio_excludes_windows_system_subtotals(self) -> None:
        self.assertAlmostEqual(observer.ratio_from_times({"user": 30.0, "system": 20.0,
                                                        "idle": 50.0, "interrupt": 10.0,
                                                        "dpc": 5.0}), 0.5)

    def test_current_reviewed_sources_pass(self) -> None:
        host.require_current_cpu_observer_sources(Path(__file__).resolve().parents[2])

    def test_modified_observer_sources_and_legacy_producer_are_rejected(self) -> None:
        with TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            producer, adapter, freeze_helper = self.write_sources(root, b"reviewed-producer")
            with patch.multiple(host, CPU_PRODUCER_SHA256=gate.sha256(producer),
                                CPU_ADAPTER_SHA256=gate.sha256(adapter),
                                FREEZE_HELPER_SHA256=gate.sha256(freeze_helper)):
                host.require_current_cpu_observer_sources(root)
                for dependency in (adapter, freeze_helper):
                    with self.subTest(dependency=dependency.name):
                        original = dependency.read_bytes()
                        dependency.write_bytes(b"changed")
                        with self.assertRaisesRegex(ValueError, "unreviewed"):
                            host.require_current_cpu_observer_sources(root)
                        dependency.write_bytes(original)
                producer.write_bytes(b"changed")
                with patch.object(host, "LEGACY_PRODUCER_SHA256", frozenset({gate.sha256(producer)})):
                    with self.assertRaisesRegex(ValueError, "not the CPU observer"):
                        host.require_current_cpu_observer_sources(root)
