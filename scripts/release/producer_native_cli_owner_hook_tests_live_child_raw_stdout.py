from __future__ import annotations

import os
import sys
import subprocess
import socket
import tempfile
import unittest
from pathlib import Path
import produce_html_performance_evidence as typed_producer
import verify_html_performance_evidence as gate


class NativeCliOwnerHookTestsLiveChildRawStdoutCases(unittest.TestCase):
    @unittest.skipUnless(hasattr(socket, "AF_UNIX"), "Unix-domain socket synchronization required")
    def test_live_child_raw_stdout_rename_prevents_completed_evidence(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            log_directory = root / "logs"
            log_directory.mkdir()
            ready_path = root / "helper-ready.sock"
            coordinator_path = root / "raw-coordinator.sock"
            ready_listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            ready_listener.bind(str(ready_path))
            ready_listener.listen(1)
            ready_listener.settimeout(15)
            coordinator_code = (
                "import socket,sys; server=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM); "
                "server.bind(sys.argv[2]); server.listen(1); ready=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM); "
                "ready.connect(sys.argv[1]); ready.sendall(b'ready'); ready.close(); "
                "connection,_=server.accept(); path=connection.recv(4096).decode(); "
                "renamed=path.removesuffix('stdout.raw')+'stdout.moved'; "
                "import os; os.replace(path,renamed); connection.sendall(b'renamed'); "
                "connection.close(); server.close()"
            )
            child_code = (
                "import glob,os,socket,sys; os.write(1,b'owned raw'); "
                "paths=glob.glob(sys.argv[2]+'/tool-query-*/stdout.raw'); "
                "assert len(paths)==1; connection=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM); "
                "connection.connect(sys.argv[1]); connection.sendall(paths[0].encode()); "
                "assert connection.recv(16)==b'renamed'; connection.close()"
            )
            coordinator = subprocess.Popen(
                [sys.executable, "-c", coordinator_code, str(ready_path), str(coordinator_path)],
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
            try:
                ready_connection, _ = ready_listener.accept()
                with ready_connection:
                    self.assertEqual(ready_connection.recv(16), b"ready")
                with self.assertRaisesRegex(RuntimeError, "measurement cleanup failed") as caught:
                    typed_producer.observe_native_cli_command(
                        [sys.executable, "-c", child_code, str(coordinator_path), str(log_directory)],
                        role="tool-query", cwd=root, env={"PATH": os.environ["PATH"]},
                        log_directory=log_directory, attempt_token="e" * 64, label="rename-live-raw",
                    )
                self.assertEqual(coordinator.wait(timeout=15), 0)
            finally:
                ready_listener.close()
                if coordinator.poll() is None:
                    coordinator.kill()
                    coordinator.wait()
            self.assertIn("FileNotFoundError", str(caught.exception))
            self.assertEqual(list(log_directory.glob("tool-query-*/lifecycle.json")), [])
            self.assertEqual(list(log_directory.glob("tool-query-*/stdout.moved"))[0].read_bytes(), b"owned raw")

    def test_failed_actual_hook_never_returns_completed_evidence(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            with self.assertRaises(subprocess.CalledProcessError):
                typed_producer.observe_native_cli_command([sys.executable, "-c", "raise SystemExit(7)"],
                    role="build", cwd=root, env={"PATH": os.environ["PATH"]}, log_directory=root,
                    attempt_token="b" * 64, label="probe-1-unit")
            lifecycle = gate.read_json(next(root.glob("build-*/lifecycle.json")))
            self.assertEqual(lifecycle["exitCode"], 7)
            self.assertTrue(lifecycle["groupClosed"])
            self.assertTrue(lifecycle["rawFdsClosed"])

    def test_unchecked_nonzero_returns_closed_actual_evidence(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            evidence = typed_producer.observe_native_cli_command(
                [sys.executable, "-c", "import os;os.write(1,b'out');os.write(2,b'err');raise SystemExit(7)"],
                role="tool-query", cwd=root, env={"PATH": os.environ["PATH"]},
                log_directory=root / "logs", attempt_token="f" * 64,
                label="probe-nonzero-closed", check=False,
            )
            record = evidence.observation
            lifecycle = gate.read_json(Path(gate._text(evidence.lifecycle["path"], "lifecycle")))
            self.assertEqual(record["actualExit"], 7)
            self.assertIs(record["reaped"], True)
            self.assertEqual(record["errors"], [])
            self.assertEqual(lifecycle["exitCode"], 7)
            self.assertIs(lifecycle["groupClosed"], True)
            self.assertIs(lifecycle["rawFdsClosed"], True)
            for key, expected in (("stdout", b"out"), ("stderr", b"err")):
                pin = gate._object(record[key], key)
                self.assertEqual(Path(gate._text(pin["path"], key)).read_bytes(), expected)
