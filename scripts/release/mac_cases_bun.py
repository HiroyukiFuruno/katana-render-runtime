from __future__ import annotations

from pathlib import Path
import copy
import io
import os
import stat
import subprocess
import tempfile
import unittest
import zipfile

from mac_fixture_api import EVIDENCE
from mac_fixture_bun import BUN_ARCHIVE, BUN_BINARY, BUN_BINARY_SHA256, BUN_RELEASE, fixture_bun_binding


class TrustedBunTest(unittest.TestCase):
    def test_official_bun_archive_requires_exact_asset_and_safe_regular_binary(self) -> None:
        binding = EVIDENCE.materialize_trusted_bun(BUN_RELEASE, BUN_ARCHIVE)
        self.assertEqual(binding, fixture_bun_binding())

        wrong_digest = copy.deepcopy(BUN_RELEASE)
        wrong_digest["assets"][0]["digest"] = "sha256:" + "f" * 64
        with self.assertRaisesRegex(EVIDENCE.EvidenceError, "digest"):
            EVIDENCE.materialize_trusted_bun(wrong_digest, BUN_ARCHIVE)

        unsafe_archive = io.BytesIO()
        with zipfile.ZipFile(unsafe_archive, "w", compression=zipfile.ZIP_STORED) as output:
            directory = zipfile.ZipInfo("bun-darwin-aarch64/")
            directory.external_attr = (stat.S_IFDIR | 0o755) << 16 | 0x10
            output.writestr(directory, b"")
            executable = zipfile.ZipInfo("../bun")
            executable.external_attr = (stat.S_IFREG | 0o755) << 16
            output.writestr(executable, BUN_BINARY)
        archive = unsafe_archive.getvalue()
        changed_release = copy.deepcopy(BUN_RELEASE)
        changed_release["assets"][0]["size"] = len(archive)
        changed_release["assets"][0]["digest"] = "sha256:" + EVIDENCE.sha256_bytes(archive)
        with self.assertRaisesRegex(EVIDENCE.EvidenceError, "entries"):
            EVIDENCE.materialize_trusted_bun(changed_release, archive)

    @unittest.skipUnless(os.name == "posix", "POSIX child executable fixture is required")
    def test_real_noop_bun_wrapper_cannot_match_official_release_bytes(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            wrapper = Path(temporary) / "bun"
            wrapper.write_text(
                "#!/bin/sh\nif [ \"$1\" = \"--version\" ]; then echo 1.4.5; fi\nexit 0\n",
                encoding="utf-8",
            )
            wrapper.chmod(0o755)
            version = subprocess.run(
                (str(wrapper), "--version"), capture_output=True, text=True, check=False,
            )
            install = subprocess.run(
                (str(wrapper), "install", "--frozen-lockfile"),
                capture_output=True, text=True, check=False,
            )
            self.assertEqual((version.returncode, version.stdout.strip()), (0, "1.4.5"))
            self.assertEqual(install.returncode, 0)
            with self.assertRaisesRegex(EVIDENCE.EvidenceError, "official Bun release"):
                EVIDENCE.assert_official_bun_binary(wrapper, BUN_BINARY_SHA256)
