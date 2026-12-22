from __future__ import annotations

from pathlib import Path
from unittest.mock import patch
from urllib import request
import io
import macos_rust_manifest
import macos_rust_proof
import tarfile
import tempfile

from mac_fixture_api import EVIDENCE
from mac_fixture_base import EvidenceCase
from mac_fixture_metadata import BASE, HEAD, NOW, REPOSITORY
from mac_fixture_receipt import snapshots, valid_comment
from mac_fixture_rust import fixture_rust_archives, fixture_rust_files


class RustArchivesEvidenceTest(EvidenceCase):
    def test_rustup_checksum_must_be_for_the_stable_native_installer(self) -> None:
        digest = b"8" * 64
        url = "https://static.rust-lang.org/rustup/dist/aarch64-apple-darwin/rustup-init.sha256"
        with patch.object(request, "urlopen") as fetch:
            response = fetch.return_value.__enter__.return_value
            response.geturl.return_value = url
            response.read.return_value = digest + b" *./rustup-init\n"
            self.assertEqual(macos_rust_proof.rustup_digest(), digest.decode())
            fetch.assert_called_once_with(url, timeout=15)
            for value in (digest, digest + b" *./another-file", digest + b"  rustup-init\nextra"):
                response.read.return_value = value
                with self.subTest(value=value), self.assertRaises(EVIDENCE.EvidenceError):
                    macos_rust_proof.rustup_digest()
            response.read.return_value = digest + b"  rustup-init\n"
            response.geturl.return_value = url.replace("aarch64", "x86_64")
            with self.assertRaisesRegex(EVIDENCE.EvidenceError, "redirect"):
                macos_rust_proof.rustup_digest()

    def test_official_rust_archives_bind_installed_tool_bytes_and_component_tree(self) -> None:
        components, archives = fixture_rust_archives()
        proof = EVIDENCE.derive_rust_component_proof(components, archives)
        self.assertEqual(set(proof.components), set(EVIDENCE.RUST_COMPONENT_PACKAGES))
        self.assertEqual(set(proof.executables), set(EVIDENCE.RUST_EXECUTABLE_PATHS))
        with tempfile.TemporaryDirectory() as temporary:
            rust_root = Path(temporary)
            contents = {path: data for files in fixture_rust_files().values() for path, data in files.items()}
            self.assertEqual(set(contents), set(proof.files))
            for relative, (executable_bits, _digest) in proof.files.items():
                path = rust_root / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(contents[relative])
                path.chmod(0o644 | executable_bits)
            EVIDENCE.verify_installed_rust_components(rust_root, proof)
            (rust_root / "bin/cargo").write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
            with self.assertRaisesRegex(EVIDENCE.EvidenceError, "differs from official"):
                EVIDENCE.verify_installed_rust_components(rust_root, proof)

    def test_stable_manifest_binds_exact_component_archives_for_native_target(self) -> None:
        components, _archives = fixture_rust_archives()
        by_name = {component.name: component for component in components}
        rows = ['date = "2026-10-01"', "[pkg.rustc]", 'version = "1.99.0 (b940084d7 2026-09-28)"']
        for name, package in EVIDENCE.RUST_COMPONENT_PACKAGES.items():
            component = by_name[name]
            rows.extend((
                f"[pkg.{package}.target.{EVIDENCE.RUST_HOST}]",
                f'xz_url = "{component.url}"',
                f'xz_hash = "{component.xz_sha256}"',
            ))
        parsed = EVIDENCE.parse_stable_rust_components("\n".join(rows))
        self.assertEqual(parsed, components)
        invalid = "\n".join(rows).replace("static.rust-lang.org", "attacker.example", 1)
        with self.assertRaises(EVIDENCE.EvidenceError):
            EVIDENCE.parse_stable_rust_components(invalid)

    def test_official_rust_component_archive_digest_and_inventory_fail_closed(self) -> None:
        components, archives = fixture_rust_archives()
        corrupted = dict(archives)
        corrupted["cargo"] = corrupted["cargo"][:-1] + bytes([corrupted["cargo"][-1] ^ 1])
        with self.assertRaisesRegex(EVIDENCE.EvidenceError, "archive digest"):
            EVIDENCE.derive_rust_component_proof(components, corrupted)
        duplicate = dict(archives)
        package_dir = EVIDENCE.RUST_COMPONENT_ARCHIVE_DIRS["cargo"]
        top = f"{package_dir}-1.99.0-{EVIDENCE.RUST_HOST}"
        output = io.BytesIO()
        with tarfile.open(fileobj=output, mode="w:xz") as bundle:
            for directory in (top, f"{top}/{package_dir}"):
                member = tarfile.TarInfo(directory)
                member.type = tarfile.DIRTYPE
                bundle.addfile(member)
            manifest = b"file:bin/cargo\nfile:bin/cargo\n"
            member = tarfile.TarInfo(f"{top}/{package_dir}/manifest.in")
            member.size = len(manifest)
            bundle.addfile(member, io.BytesIO(manifest))
            data = b"official-cargo"
            member = tarfile.TarInfo(f"{top}/{package_dir}/bin/cargo")
            member.mode = 0o755
            member.size = len(data)
            bundle.addfile(member, io.BytesIO(data))
        duplicate["cargo"] = output.getvalue()
        replacement = tuple(
            EVIDENCE.RustComponent(item.name, item.url,
                                   EVIDENCE.sha256_bytes(duplicate["cargo"]) if item.name == "cargo" else item.xz_sha256)
            for item in components
        )
        with self.assertRaisesRegex(EVIDENCE.EvidenceError, "repeats a file"):
            EVIDENCE.derive_rust_component_proof(replacement, duplicate)
        for unsafe_member in (f"{top}/../escape", f"{top}/{package_dir}/bin/cargo-link"):
            unsafe = io.BytesIO()
            with tarfile.open(fileobj=unsafe, mode="w:xz") as bundle:
                for directory in (top, f"{top}/{package_dir}"):
                    member = tarfile.TarInfo(directory)
                    member.type = tarfile.DIRTYPE
                    bundle.addfile(member)
                manifest = b"file:bin/cargo\n"
                member = tarfile.TarInfo(f"{top}/{package_dir}/manifest.in")
                member.size = len(manifest)
                bundle.addfile(member, io.BytesIO(manifest))
                member = tarfile.TarInfo(f"{top}/{package_dir}/bin/cargo")
                member.mode = 0o755
                member.size = len(data)
                bundle.addfile(member, io.BytesIO(data))
                member = tarfile.TarInfo(unsafe_member)
                member.type = tarfile.SYMTYPE
                member.linkname = "/tmp/untrusted"
                bundle.addfile(member)
            unsafe_archives = dict(archives)
            unsafe_archives["cargo"] = unsafe.getvalue()
            unsafe_components = tuple(
                EVIDENCE.RustComponent(item.name, item.url,
                    EVIDENCE.sha256_bytes(unsafe_archives["cargo"]) if item.name == "cargo" else item.xz_sha256)
                for item in components
            )
            with self.subTest(member=unsafe_member), self.assertRaisesRegex(
                EVIDENCE.EvidenceError, "unsafe member",
            ):
                EVIDENCE.derive_rust_component_proof(unsafe_components, unsafe_archives)

    def test_manifest_fetch_failure_falls_back_to_hosted_ci(self) -> None:
        with patch.object(macos_rust_manifest, "fetch_stable_manifest_versions", side_effect=EVIDENCE.EvidenceError("offline")):
            self.assertFalse(EVIDENCE.verify_from_api(
                REPOSITORY, 7, expected_base=BASE, expected_head=HEAD,
                fetch=snapshots(valid_comment()), now=NOW, expected_workflow_digest="d" * 64,
            ))

    def test_rust_component_archive_failure_falls_back_to_hosted_ci(self) -> None:
        with patch.object(
            macos_rust_proof, "fetch_official_rust_component_proof",
            side_effect=EVIDENCE.EvidenceError("official Rust archive unavailable"),
        ):
            self.assertFalse(EVIDENCE.verify_from_api(
                REPOSITORY, 7, expected_base=BASE, expected_head=HEAD,
                fetch=snapshots(valid_comment()), now=NOW, expected_workflow_digest="d" * 64,
            ))
