from __future__ import annotations

import hashlib
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import html_performance_frozen_binary as binary_freeze
import verify_html_performance_evidence as gate


@unittest.skipIf(os.name == "nt", "macOS producerのPOSIX no-follow実FD単体契約")
class BinaryFreezeUnitTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.binary = self.root / "binary"
        self.binary.write_bytes(b"unit binary source")
        self.frozen = self.root / "frozen/binary"

    def test_regular_single_fd_copy_keeps_bytes_sha_and_readonly_mode(self) -> None:
        checksum = binary_freeze.freeze_binary(self.binary, self.frozen)
        self.assertEqual(checksum, gate.sha256(self.binary))
        self.assertEqual(checksum, gate.sha256(self.frozen))
        self.assertEqual(self.frozen.read_bytes(), self.binary.read_bytes())
        self.assertEqual(self.frozen.stat().st_mode & 0o777, 0o555)

    def test_symlink_source_or_destination_namespace_is_rejected(self) -> None:
        link = self.root / "link"
        link.symlink_to(self.binary)
        with self.assertRaises(ValueError):
            binary_freeze.freeze_binary(link, self.frozen)
        link.unlink()
        link.symlink_to(self.root, target_is_directory=True)
        with self.assertRaises(ValueError):
            binary_freeze.freeze_binary(self.binary, link / "frozen/binary")
        self.assertFalse(self.frozen.exists())

    def test_identity_hash_and_read_failures_close_real_source_fd(self) -> None:
        original_open = os.open
        original_fstat = os.fstat
        descriptors: list[int] = []
        def opened(path: str | os.PathLike[str], flags: int) -> int:
            descriptor = original_open(path, flags)
            descriptors.append(descriptor)
            no_follow: object = getattr(os, "O_NOFOLLOW", None)
            if not isinstance(no_follow, int):
                raise AssertionError("POSIX no-follow flag is missing")
            self.assertNotEqual(flags & no_follow, 0)
            return descriptor
        for failure in ("identity", "path-replace", "hash", "read"):
            destination = self.root / failure / "binary"
            calls = 0
            def status(descriptor: int, failure_value: str = failure) -> os.stat_result:
                nonlocal calls
                calls += 1
                if calls == 2:
                    if failure_value == "identity":
                        self.binary.write_bytes(b"mutated actual source")
                    elif failure_value == "path-replace":
                        replacement = self.root / "replacement"
                        replacement.write_bytes(b"actual replaced path")
                        replacement.replace(self.binary)
                    elif failure_value == "read":
                        raise OSError("unit stat read failed")
                return original_fstat(descriptor)
            with self.subTest(failure=failure), patch.object(os, "open", side_effect=opened), \
                    patch.object(os, "fstat", side_effect=status):
                if failure == "hash":
                    with patch.object(hashlib, "file_digest", return_value=hashlib.sha256(b"incorrect bytes")), \
                            self.assertRaisesRegex(ValueError, "SHA differs"):
                        binary_freeze.freeze_binary(self.binary, destination)
                else:
                    with self.assertRaises((ValueError, OSError)):
                        binary_freeze.freeze_binary(self.binary, destination)
            with self.assertRaises(OSError):
                original_fstat(descriptors[-1])
