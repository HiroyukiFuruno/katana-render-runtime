from __future__ import annotations

import os
import sys
import signal
import tempfile
import unittest
from pathlib import Path
import produce_html_performance_evidence as typed_producer
import verify_html_performance_evidence as gate


class NativeCliOwnerHookTestsWorkerNativeFdProjectionCases(unittest.TestCase):
    def test_worker_native_fd_projection_keeps_environment_values_private(self) -> None:
        marker = "synthetic-private-retention-marker-2b87"
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            environment = {"PATH": os.environ["PATH"], "KRR_UNIT_SECRET": marker,
                           **{key: "synthetic" for key in typed_producer.WORKER_METADATA_KEYS}}
            lifecycles: list[Path] = []
            runtime: list[gate.JsonObject] = []
            result = typed_producer._measurement_command(
                [str(Path(sys.executable).resolve()), "-c", "pass"], role="worker", cwd=root,
                env=environment, log_directory=root / "logs", native_attempt_token="f" * 64,
                lifecycle_sink=lifecycles.append, runtime_execution_sink=runtime.append,
            )
            self.assertEqual(result.returncode, 0)
            self.assertEqual(len(lifecycles), 1)
            self.assertEqual(len(runtime), 1)
            raw = lifecycles[0].read_bytes()
            self.assertNotIn(marker.encode(), raw)
            lifecycle = gate.read_json(lifecycles[0])
            closure = gate._object(lifecycle["nativeRawFdClosure"], "native closure")
            self.assertEqual(closure["schema"], "krr-native-raw-fd-closure-v2")
            self.assertNotIn("environment", closure)
            self.assertEqual(closure["environmentProjection"],
                             typed_producer._worker_environment_projection(environment))
            self.assertEqual(closure["environmentSha256"], runtime[0]["actualEnvironmentSha256"])
            raw_refs = gate._objects(lifecycle["raw"], "worker raw")
            raw_refs.extend(gate._object(closure[key], "observer raw") for key in ("stdout", "stderr"))
            for ref in raw_refs:
                self.assertNotIn(marker.encode(), Path(gate._text(ref["path"], "raw path")).read_bytes())

    def test_txt_mapping_without_access_is_read_only_but_writable_controls_remain_holders(self) -> None:
        identity = (0x1000010, 833523274)

        def record(descriptor: str, access: str | None, inode: int = identity[1]) -> bytes:
            fields = ["p40633", "g40633", f"f{descriptor}"]
            if access is not None:
                fields.append(f"a{access}")
            fields.extend(["tREG", f"D{identity[0]:x}", f"i{inode}"])
            return ("\n".join(fields) + "\n").encode("ascii")

        text = record("txt", " ")
        writable = record("3", "w")
        used = record("4", "u")
        unknown = record("5", None)
        for raw in (text, record("txt", ""), record("3", "r")):
            self.assertEqual(typed_producer._writable_raw_holders(raw, [identity]), [])
        for raw in (writable, used, unknown, record("5", " "), record("txt", None)):
            holders = typed_producer._writable_raw_holders(raw, [identity])
            self.assertEqual(len(holders), 1)

        with self.assertRaisesRegex(ValueError, "raw FD observer identity differs"):
            typed_producer._writable_raw_holders(record("txt", "", inode=identity[1] + 1), [identity])

    def test_escaped_session_holding_raw_is_failed_without_signalling_unknown_pid(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            marker = root / "owned-test-child.json"
            child = ("import os,json,time;from pathlib import Path;"
                     f"Path({str(marker)!r}).write_text(json.dumps({{'pid':os.getpid(),'group':os.getpgrp()}}));"
                     "time.sleep(30)")
            parent = ("import subprocess,sys,time;from pathlib import Path;"
                      f"subprocess.Popen([sys.executable,'-c',{child!r}],start_new_session=True);"
                      f"p=Path({str(marker)!r});deadline=time.monotonic()+3\n"
                      "while not p.exists():\n"
                      " if time.monotonic()>=deadline:raise RuntimeError('controlled child marker timeout')\n"
                      " time.sleep(0.01)\n")
            pid: int | None = None
            try:
                with self.assertRaisesRegex(RuntimeError, "unknown writable holders"):
                    typed_producer.observe_native_cli_command([sys.executable, "-c", parent],
                        role="tool-query", cwd=root, env={"PATH": os.environ["PATH"]},
                        log_directory=root / "logs", attempt_token="c" * 64, label="probe-1-unit")
                pid = gate._integer(gate.read_json(marker)["pid"], "controlled child pid")
                os.kill(pid, 0)
                lifecycle = gate.read_json(next((root / "logs").glob("tool-query-*/lifecycle.json")))
                self.assertTrue(lifecycle["groupClosed"])
                self.assertFalse(lifecycle["rawFdsClosed"])
                self.assertFalse(lifecycle["descendantClosureProved"])
                self.assertIn("unknown writable holders", str(lifecycle["failure"]))
                self.assertIn("unknown writable holders", str(lifecycle["cleanupFailure"]))
                closure = gate._object(lifecycle["nativeRawFdClosure"], "native closure")
                self.assertIn(pid, [gate._object(row, "holder")["pid"] for row in gate._array(closure["holders"], "holders")])
            finally:
                if pid is None and marker.exists():
                    pid = gate._integer(gate.read_json(marker)["pid"], "controlled child pid")
                if pid is not None:
                    try:
                        os.kill(pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass

    def test_native_same_group_descendant_is_closed_before_raw_acceptance(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            evidence = typed_producer.observe_native_cli_command(
                [sys.executable, str(Path(__file__).with_name("produce_html_performance_evidence_test.py").resolve()), "--lifecycle-fixture", "parent"],
                role="tool-query", cwd=root, env={"PATH": os.environ["PATH"]},
                log_directory=root / "logs", attempt_token="d" * 64, label="probe-1-unit")
            lifecycle = gate.read_json(Path(gate._text(evidence.lifecycle["path"], "lifecycle")))
            self.assertTrue(lifecycle["rawFdsClosed"])
            self.assertEqual(gate._object(lifecycle["nativeRawFdClosure"], "closure")["holders"], [])

    def test_actual_hook_binds_closed_raw_pid_and_environment(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            environment = {"PATH": os.environ["PATH"], "KRR_UNIT_VALUE": "opaque unit value"}
            evidence = typed_producer.observe_native_cli_command(
                [sys.executable, "-c", "import os;os.write(1,b'raw out');os.write(2,b'raw err')"],
                role="tool-query", cwd=root, env=environment, log_directory=root / "logs",
                attempt_token="a" * 64, label="probe-1-unit",
            )
            record = evidence.observation
            lifecycle = gate.read_json(Path(gate._text(evidence.lifecycle["path"], "lifecycle")))
            self.assertEqual(record["environment"], environment)
            self.assertEqual(record["pid"], gate._object(lifecycle["identity"], "identity")["pid"])
            self.assertIs(record["reaped"], True)
            self.assertEqual(record["errors"], [])
            self.assertEqual(record["attemptToken"], "a" * 64)
            self.assertGreaterEqual(int(str(record["endedNs"])), int(str(record["startedNs"])))
            for key, expected in (("stdout", b"raw out"), ("stderr", b"raw err")):
                pin = gate._object(record[key], key)
                self.assertEqual(Path(gate._text(pin["path"], key)).read_bytes(), expected)
                self.assertEqual(pin["size"], len(expected))
