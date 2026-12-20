from __future__ import annotations

from pathlib import Path
from unittest.mock import patch
import io
import macos_rust_manifest
import macos_rust_proof
import tarfile
import tempfile

from mac_fixture_api import EVIDENCE
from mac_fixture_base import EvidenceCase
from mac_fixture_metadata import BASE, HEAD, NOW, REPOSITORY
from mac_fixture_receipt import snapshots, valid_comment
from mac_fixture_rust import fixture_rust_archives


class RustArchivesEvidenceTest(EvidenceCase):
    def test_official_rust_archives_bind_installed_tool_bytes_and_component_tree(self) -> None:
        components, archives = fixture_rust_archives()
        proof = EVIDENCE.derive_rust_component_proof(components, archives)
        self.assertEqual(set(proof.components), set(EVIDENCE.RUST_COMPONENT_PACKAGES))
        self.assertEqual(set(proof.executables), set(EVIDENCE.RUST_EXECUTABLE_PATHS))
        with tempfile.TemporaryDirectory() as temporary:
            rust_root = Path(temporary)
            for relative, (executable_bits, _digest) in proof.files.items():
                path = rust_root / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                data = next(
                    content for name, files in {
                        "rustc": {"bin/rustc": b"official-rustc"},
                        "cargo": {"bin/cargo": b"official-cargo"},
                        "clippy": {"bin/cargo-clippy": b"official-cargo-clippy", "bin/clippy-driver": b"official-clippy-driver"},
                        "rustfmt": {"bin/rustfmt": b"official-rustfmt"},
                        "rust-std": {"lib/rustlib/aarch64-apple-darwin/lib/libstd.rlib": b"official-std"},
                    }.items() for candidate, content in files.items() if candidate == relative
                )
                path.write_bytes(data)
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
