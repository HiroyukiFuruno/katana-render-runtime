from __future__ import annotations

from pathlib import Path
from unittest.mock import patch
import copy
import io
import json
import macos_environment
import macos_github
import macos_just
import subprocess
import tarfile
import tempfile
import unittest

from mac_fixture_api import EVIDENCE, comment_body, require_object_dict
from mac_fixture_metadata import BASE, HEAD, NOW, REPOSITORY
from mac_fixture_receipt import snapshots, valid_comment


class TrustedJustTest(unittest.TestCase):
    @staticmethod
    def archive_for(binary: bytes) -> bytes:

        archive = io.BytesIO()
        with tarfile.open(fileobj=archive, mode="w:gz") as output:
            info = tarfile.TarInfo("just")
            info.size = len(binary)
            output.addfile(info, io.BytesIO(binary))
        return archive.getvalue()

    @staticmethod
    def release_for(version: str, archive: bytes) -> dict[str, object]:
        import hashlib

        asset_name = f"just-{version}-aarch64-apple-darwin.tar.gz"
        return {
            "tag_name": version,
            "draft": False,
            "prerelease": False,
            "assets": [{
                "name": asset_name,
                "browser_download_url": f"https://github.com/casey/just/releases/download/{version}/{asset_name}",
                "digest": f"sha256:{hashlib.sha256(archive).hexdigest()}",
                "size": len(archive),
            }],
        }

    def test_path_shim_with_plausible_version_and_zero_exit_is_never_run(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            hostile_bin = root / "hostile-bin"
            hostile_bin.mkdir()
            hostile_marker = root / "hostile-ran"
            trusted_marker = root / "trusted-ran"
            shim = hostile_bin / "just"
            shim.write_text(
                f"#!/bin/sh\nif [ \"$1\" = \"--version\" ]; then echo 'just 1.40.0'; "
                f"else echo hostile >> '{hostile_marker}'; fi\nexit 0\n",
                encoding="utf-8",
            )
            shim.chmod(0o755)
            trusted_binary = (
                "#!/bin/sh\n"
                "if [ \"$1\" = \"--version\" ]; then echo 'just 1.40.0'; "
                f"else echo trusted >> '{trusted_marker}'; fi\nexit 0\n"
            ).encode()
            archive = self.archive_for(trusted_binary)
            binding = EVIDENCE.materialize_trusted_just(
                self.release_for("1.40.0", archive), archive, root / "trusted", {"PATH": str(hostile_bin)}
            )
            for _command_id, argv in EVIDENCE.COMMANDS:
                bound = EVIDENCE.bind_command(argv, binding)
                if argv[0] == "just":
                    self.assertEqual(bound[0], str(binding.path))
            result = subprocess.run(
                EVIDENCE.bind_command(("just", "fmt-check"), binding),
                env={"PATH": str(hostile_bin), "JUST_TRUSTED_MARKER": str(trusted_marker)},
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(result.returncode, 0)
            self.assertTrue(trusted_marker.is_file())
            self.assertFalse(hostile_marker.exists())
            EVIDENCE.assert_trusted_just(binding)

    def test_trusted_just_rejects_digest_asset_and_path_replacement(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            binary = b"#!/bin/sh\necho 'just 1.40.0'\n"
            archive = self.archive_for(binary)
            release = self.release_for("1.40.0", archive)
            wrong_digest = copy.deepcopy(release)
            wrong_digest_assets = wrong_digest["assets"]
            if not isinstance(wrong_digest_assets, list):
                raise AssertionError("fixture release assets must be a list")
            require_object_dict(wrong_digest_assets[0])["digest"] = "sha256:" + "f" * 64
            with self.assertRaisesRegex(EVIDENCE.EvidenceError, "digest"):
                EVIDENCE.materialize_trusted_just(wrong_digest, archive, root / "wrong-digest", {})
            wrong_asset = copy.deepcopy(release)
            wrong_asset_assets = wrong_asset["assets"]
            if not isinstance(wrong_asset_assets, list):
                raise AssertionError("fixture release assets must be a list")
            require_object_dict(wrong_asset_assets[0])["browser_download_url"] = "https://example.invalid/just"
            with self.assertRaisesRegex(EVIDENCE.EvidenceError, "official release asset"):
                EVIDENCE.materialize_trusted_just(wrong_asset, archive, root / "wrong-asset", {})
            binding = EVIDENCE.materialize_trusted_just(release, archive, root / "tool", {})
            binding.path.write_bytes(b"#!/bin/sh\necho 'just 1.40.0 changed'\n")
            with self.assertRaisesRegex(EVIDENCE.EvidenceError, "changed"):
                EVIDENCE.assert_trusted_just(binding)

    def test_trusted_just_download_network_errors_fail_closed(self) -> None:
        archive = self.archive_for(b"just-placeholder")
        release = self.release_for("1.40.0", archive)
        failures = (
            EVIDENCE.error.URLError("offline"),
            EVIDENCE.error.HTTPError("https://github.com", 503, "unavailable", {}, None),
            TimeoutError("timed out"),
        )
        for failure in failures:
            with self.subTest(failure=type(failure).__name__), patch.object(
                macos_github, "api_request", return_value=release,
            ), patch.object(EVIDENCE.request, "urlopen", side_effect=failure):
                with self.assertRaisesRegex(EVIDENCE.EvidenceError, "asset download failed"):
                    EVIDENCE.download_trusted_just("token", Path("/tmp/unused"), {"PATH": "/usr/bin"})

    def test_failed_binding_setup_removes_fresh_inputs_directory(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            inputs = root / "krr-local-macos-inputs-failed"
            inputs.mkdir()
            cargo_home = inputs / "cargo-home"
            cargo_home.mkdir()
            cargo_target = inputs / "cargo-target"
            cargo_target.mkdir()
            bun_cache = inputs / "bun-cache"
            bun_cache.mkdir()
            with patch.object(macos_environment, "command_environment", return_value={"PATH": "/usr/bin:/bin"}), patch.object(
                macos_just, "download_trusted_just", side_effect=EVIDENCE.EvidenceError("offline"),
            ):
                with self.assertRaisesRegex(EVIDENCE.EvidenceError, "offline"):
                    EVIDENCE.prepare_command_environment("token", inputs, cargo_target, cargo_home, bun_cache)
            self.assertFalse(inputs.exists())

    def test_version_only_just_proof_is_rejected(self) -> None:
        good = valid_comment()
        payload = json.loads(comment_body(good).split("\n", 1)[1])
        for key in ("just_release", "just_asset", "just_asset_sha256", "just_binary_sha256", "just_path", "command_binding"):
            payload["tools"].pop(key, None)
        changed = {**good, "body": EVIDENCE.MARKER + "\n" + json.dumps(payload)}
        self.assertFalse(EVIDENCE.verify_from_api(
            REPOSITORY, 7, expected_base=BASE, expected_head=HEAD,
            fetch=snapshots(changed), now=NOW, expected_workflow_digest="d" * 64,
        ))
