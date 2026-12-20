from __future__ import annotations

import errno
import os
import subprocess
import signal
from typing import BinaryIO
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from collections.abc import Mapping
import produce_html_performance_evidence as typed_producer
import verify_html_performance_evidence as gate


@unittest.skipUnless(os.name == "posix", "POSIX ownership boundary unit only")
class MeasurementLifecycleUnitTests(unittest.TestCase):
    def test_polled_exit_code_is_validated(self) -> None:
        with patch.object(subprocess, "Popen") as constructor:
            process = constructor.return_value
            bad_values: tuple[object, ...] = (True, {}, b"0", "0", [0])
            for value in bad_values:
                with self.subTest(value=value):
                    process.poll.return_value = value
                    with self.assertRaises(ValueError):
                        typed_producer._measurement_exit(process)
            for value, exited in ((None, False), (0, True), (-9, True)):
                with self.subTest(value=value):
                    process.poll.reset_mock()
                    process.poll.return_value = value
                    self.assertIs(typed_producer._measurement_exit(process), exited)
                    process.poll.assert_called_once_with()

    def test_observation_failure_still_kills_and_reaps_owned_child(self) -> None:
        with patch.object(subprocess, "Popen") as constructor, \
                patch.object(typed_producer, "_measurement_exit", side_effect=ValueError("identity differs")), \
                patch.object(os, "killpg") as group, \
                patch.object(typed_producer, "_measurement_group_exists", return_value=False):
            process = constructor.return_value
            process.pid = 42
            with self.assertRaisesRegex(RuntimeError, "identity differs"):
                typed_producer._close_measurement_group(process)
            self.assertEqual([call.args for call in group.call_args_list], [(42, signal.SIGTERM), (42, signal.SIGKILL)])
            process.kill.assert_called_once_with()
            process.wait.assert_called_once()
            self.assertGreaterEqual(process.wait.call_args.kwargs["timeout"], 0)
            self.assertLessEqual(process.wait.call_args.kwargs["timeout"], 10)

    def test_permission_or_remaining_group_never_becomes_closed(self) -> None:
        for observed in (True, PermissionError(errno.EPERM, "denied")):
            with self.subTest(observed=observed), patch.object(subprocess, "Popen") as constructor, \
                    patch.object(typed_producer, "_measurement_exit", return_value=True), \
                    patch.object(os, "killpg"), \
                    patch.object(typed_producer, "MEASUREMENT_CLEANUP_SECONDS", 0.02), \
                    patch.object(typed_producer, "_measurement_group_exists",
                                 side_effect=observed if isinstance(observed, Exception) else None,
                                 return_value=observed):
                process = constructor.return_value
                process.pid = 42
                with self.assertRaisesRegex(RuntimeError, "cleanup deadline"):
                    typed_producer._close_measurement_group(process)
                process.kill.assert_called_once_with()
                process.wait.assert_called_once()

    def test_spawn_failure_keeps_raw_files_and_closes_open_fds(self) -> None:
        handles: list[BinaryIO] = []

        def rejected(args: list[str], *, cwd: Path | None, env: Mapping[str, str] | None,
                     stdin: int, stdout: BinaryIO, stderr: BinaryIO,
                     start_new_session: bool) -> subprocess.Popen[bytes]:
            del args, cwd, env
            self.assertEqual(stdin, subprocess.DEVNULL)
            self.assertTrue(start_new_session)
            handles.extend([stdout, stderr])
            self.assertFalse(stdout.closed)
            self.assertFalse(stderr.closed)
            stdout.write(b"opened stdout")
            stderr.write(b"opened stderr")
            raise OSError("spawn rejected")

        with tempfile.TemporaryDirectory() as temporary, patch.object(subprocess, "Popen", side_effect=rejected):
            logs = Path(temporary) / "raw"
            with self.assertRaisesRegex(OSError, "spawn rejected"):
                typed_producer._measurement_command(["unit"], role="worker", log_directory=logs)
            self.assertEqual(len(handles), 2)
            self.assertTrue(all(handle.closed for handle in handles))
            folders = list(logs.iterdir())
            self.assertEqual(len(folders), 1)
            self.assertEqual((folders[0] / "stdout.raw").read_bytes(), b"opened stdout")
            self.assertEqual((folders[0] / "stderr.raw").read_bytes(), b"opened stderr")
            record = gate.read_json(folders[0] / "lifecycle.json")
            self.assertIs(record["groupClosed"], False)
            self.assertIs(record["rawFdsClosed"], True)
            self.assertIn("spawn rejected", gate._text(record["failure"], "failure"))

    def test_native_spawn_failure_still_observes_raw_fd_closure(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            logs = root / "raw"
            with patch.object(typed_producer, "_native_raw_fd_closure", return_value={"holders": []}) as closure:
                with self.assertRaises(FileNotFoundError):
                    typed_producer._measurement_command(
                        [str(root / "missing-worker")], role="worker", log_directory=logs,
                        cwd=root, env=dict(os.environ), native_attempt_token="spawn-failure",
                    )
            self.assertTrue(closure.called)
            record = gate.read_json(next(logs.iterdir()) / "lifecycle.json")
            self.assertIs(record["groupClosed"], False)
            self.assertIs(record["rawFdsClosed"], True)
            self.assertNotIn("native cleanup deadline missing", str(record))
