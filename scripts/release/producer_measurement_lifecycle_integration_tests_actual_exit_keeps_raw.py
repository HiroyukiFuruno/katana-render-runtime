from __future__ import annotations

import os
import sys
import subprocess
import signal
import threading
import tempfile
from pathlib import Path
from unittest.mock import patch
import produce_html_performance_evidence as typed_producer
import verify_html_performance_evidence as gate
from producer_measurement_lifecycle_integration_tests_fixture import MeasurementLifecycleIntegrationTestsFixture


class MeasurementLifecycleIntegrationTestsActualExitKeepsRawCases(MeasurementLifecycleIntegrationTestsFixture):
    def test_actual_exit_keeps_raw_channels_and_group_closure(self) -> None:
        completed = self.invoke("exit")
        self.assertEqual(completed.returncode, 0)
        self.assertEqual(completed.stdout, b"fixture stdout\n")
        self.assertEqual(completed.stderr, b"fixture stderr\n")
        self.assertEqual(self.evidence()["exitCode"], 0)

    def test_actual_nonzero_preserves_original_error_and_raw(self) -> None:
        with self.assertRaises(subprocess.CalledProcessError) as caught:
            self.invoke("nonzero")
        self.assertEqual(caught.exception.returncode, 7)
        self.assertEqual(caught.exception.stdout, b"fixture stdout\n")
        self.assertEqual(caught.exception.stderr, b"fixture stderr\n")
        self.assertEqual(self.evidence()["exitCode"], 7)

    def test_actual_successful_parent_cannot_leave_stream_holding_child(self) -> None:
        completed = self.invoke("parent")
        self.assertEqual(completed.returncode, 0)
        self.assertIn(b"child=", completed.stdout)
        self.evidence()

    def test_actual_timeout_terminates_term_ignoring_child_and_preserves_raw(self) -> None:
        limits = dict(typed_producer.MEASUREMENT_LIMITS)
        limits["worker"] = 0.5
        with patch.object(typed_producer, "MEASUREMENT_LIMITS", limits):
            with self.assertRaises(subprocess.TimeoutExpired) as caught:
                self.invoke("ignore")
        self.assertIn(b"fixture stdout", typed_producer._bytes(caught.exception.output, "stdout"))
        self.assertIn(b"fixture stderr", typed_producer._bytes(caught.exception.stderr, "stderr"))
        self.assertIn("TimeoutExpired", gate._text(self.evidence()["failure"], "failure"))

    def test_actual_interrupt_closes_child_before_propagation(self) -> None:
        timer = threading.Timer(0.5, os.kill, args=(os.getpid(), signal.SIGINT))
        timer.start()
        try:
            with self.assertRaises(KeyboardInterrupt):
                self.invoke("wait")
        finally:
            timer.cancel()
            timer.join(timeout=1)
        self.assertIn("KeyboardInterrupt", gate._text(self.evidence()["failure"], "failure"))

    def test_native_cleanup_interrupt_is_deferred_until_raw_closure(self) -> None:
        with self.assertRaises(KeyboardInterrupt):
            self.invoke("interrupt-parent-on-term", native=True)
        evidence = self.evidence()
        self.assertIn("KeyboardInterrupt", gate._text(evidence["failure"], "failure"))
        self.assertTrue(evidence["rawFdsClosed"])
        closure = gate._object(evidence["nativeRawFdClosure"], "native closure")
        self.assertEqual(gate._array(closure["holders"], "raw holders"), [])

    def test_binary_stdin_uses_regular_file_and_reaches_child(self) -> None:
        payload = b"complete object-id batch input\n"
        code = "import os,stat; assert stat.S_ISREG(os.fstat(0).st_mode); os.write(1, os.read(0, 4096))"
        completed = typed_producer._measurement_command(
            [sys.executable, "-c", code], role="tool-query", log_directory=self.logs,
            input_bytes=payload,
        )
        self.assertEqual(completed.stdout, payload)
        self.assertEqual(completed.returncode, 0)
        records = list(self.logs.glob("tool-query-*/lifecycle.json"))
        self.assertEqual(len(records), 1)
        self.assertTrue(gate.read_json(records[0])["groupClosed"])

    def test_immutable_git_batches_do_not_retain_raw_output(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root, source_path = self.create_git_fixture(Path(temporary))
            first_oid = gate.git(root, "rev-parse", "HEAD:source.py").strip()
            source_path.write_text("second source\n")
            self.commit_git_fixture(root, "second source")
            second_oid = gate.git(root, "rev-parse", "HEAD:source.py").strip()
            self.assertNotEqual(first_oid, second_oid)
            query = typed_producer._make_git_query(self.logs, scratch_root=self.logs.parent.resolve())
            argv = ("cat-file", "--batch")
            first_input, second_input = (oid.encode("ascii") + b"\n" for oid in (first_oid, second_oid))
            first = query(root, argv, first_input, False)
            second = query(root, argv, second_input, False)
            self.assertEqual(query(root, argv, first_input, False), first)
            for payload, object_id, content in ((first, first_oid, b"value = 1\n"),
                                                (second, second_oid, b"second source\n")):
                self.assertEqual(payload, f"{object_id} blob {len(content)}\n".encode() + content + b"\n")
            scratch = self.logs.parent / "html-performance-transport-scratch"
            self.assertFalse(self.logs.exists())
            self.assertEqual(list(scratch.iterdir()), [])
            with self.assertRaises(subprocess.CalledProcessError):
                query(Path(temporary), argv, first_input, False)
            self.assertEqual(list(scratch.iterdir()), [])

    def test_producer_git_query_reads_real_temporary_repository(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root, source_path = self.create_git_fixture(Path(temporary))
            git_query = typed_producer._make_git_query(self.logs, scratch_root=self.logs.parent.resolve())
            snapshot = typed_producer.source(root, git_query=git_query)
            self.assertEqual(typed_producer.source(root, git_query=git_query), snapshot)
            self.assertEqual(snapshot["head"], gate.git(root, "rev-parse", "HEAD").strip())
            records = gate.records_map(snapshot["files"])
            self.assertIn(str(source_path), records)
            self.assertEqual(records[str(source_path)], (gate.sha256(source_path), source_path.stat().st_size))
            lifecycle_records = list(self.logs.glob("tool-query-*/lifecycle.json"))
            cat_file_calls = [path for path in lifecycle_records
                              if gate._array(gate.read_json(path)["argv"], "Git argv")[-2:]
                              == ["cat-file", "--batch"]]
            self.assertEqual(cat_file_calls, [])
            for path in lifecycle_records:
                row = gate.read_json(path)
                self.assertTrue(row["groupClosed"])
                self.assertTrue(row["rawFdsClosed"])
            source_path.write_text("value = 2\n")
            self.commit_git_fixture(root, "updated fixture")
            updated = typed_producer.source(root, git_query=git_query)
            self.assertNotEqual(updated["head"], snapshot["head"])
            updated_lifecycles = list(self.logs.glob("tool-query-*/lifecycle.json"))
            updated_cat_file_calls = [path for path in updated_lifecycles
                                      if gate._array(gate.read_json(path)["argv"], "Git argv")[-2:]
                                      == ["cat-file", "--batch"]]
            self.assertEqual(updated_cat_file_calls, [])
