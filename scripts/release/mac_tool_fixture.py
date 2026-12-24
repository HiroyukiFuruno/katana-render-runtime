from __future__ import annotations

from collections.abc import Mapping
import hashlib
import io
from pathlib import Path
import struct
import tarfile
from typing import TypeGuard, cast

from local_macos_tool_provenance import fetch_official_host_tool_proof
from macos_official_sources import FORMULA_API
from macos_temurin import JAVA_RELEASE_API
from macos_tool_model import CELLAR, HostToolProof, InventoryEntry


def _fixture_object_shape(value: object) -> TypeGuard[dict[str, object]]:
    return isinstance(value, dict) and all(isinstance(key, str) for key in value)


def fixture_object(value: object) -> dict[str, object]:
    if not _fixture_object_shape(value):
        raise AssertionError("official fixture metadata must be a string-keyed object")
    return value


def _fixture_array_shape(value: object) -> TypeGuard[list[object]]:
    return isinstance(value, list)


def fixture_array(value: object) -> list[object]:
    if not _fixture_array_shape(value):
        raise AssertionError("official fixture metadata must be an array")
    return value


def bottle_files(value: dict[str, object]) -> dict[str, object]:
    return fixture_object(fixture_object(fixture_object(value["bottle"])["stable"])["files"])


def digest(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def macho(dependencies: tuple[str, ...] = (), rpaths: tuple[str, ...] = (),
          *, names: tuple[str, ...] = (), filetype: int = 2) -> bytes:
    commands = []
    for command, paths, base in ((0xC, dependencies, 24), (0x8000001C, rpaths, 12), (0xD, names, 24)):
        for path in paths:
            content = path.encode() + b"\0"
            size = (base + len(content) + 7) // 8 * 8
            header = struct.pack("<III", command, size, base)
            if base == 24:
                header += b"\0" * 12
            commands.append(header + content + b"\0" * (size - base - len(content)))
    body = b"".join(commands)
    return struct.pack("<IIIIIIII", 0xFEEDFACF, 0x0100000C, 0, filetype, len(commands), len(body), 0, 0) + body


def archive(files: Mapping[str, bytes | tuple[str, str]], *, extra: list[tarfile.TarInfo] | None = None) -> bytes:
    output = io.BytesIO()
    with tarfile.open(fileobj=output, mode="w:gz", format=tarfile.PAX_FORMAT) as target:
        for path, value in files.items():
            entry = tarfile.TarInfo(path)
            entry.mode = 0o644 if path.endswith("INSTALL_RECEIPT.json") else 0o755
            if isinstance(value, tuple):
                entry.type = tarfile.SYMTYPE
                entry.linkname = value[1]
                target.addfile(entry)
            else:
                entry.size = len(value)
                target.addfile(entry, io.BytesIO(value))
        for entry in extra or []:
            target.addfile(entry, io.BytesIO(b"x" * entry.size) if entry.isfile() else None)
    return output.getvalue()


def formula(name: str, bottle: bytes, dependencies: list[str]) -> dict[str, object]:
    sha = digest(bottle)
    return {
        "name": name, "full_name": name, "versions": {"stable": "1.0", "bottle": True}, "revision": 0,
        "dependencies": dependencies, "recommended_dependencies": [], "build_dependencies": ["compiler-only"],
        "bottle": {"stable": {"root_url": "https://ghcr.io/v2/homebrew/core", "files": {
            tag: {"cellar": CELLAR, "sha256": sha,
                  "url": f"https://ghcr.io/v2/homebrew/core/{name.replace('@', '/')}/blobs/sha256:{sha}"}
            for tag in ("arm64_tahoe", "arm64_golden_gate")
        }}},
    }


class OfficialFixture:
    def __init__(self, *, external_dependency: str | None = None, graphviz_wrapper: bool = False) -> None:
        dependencies = (external_dependency or "/opt/homebrew/opt/cairo/lib/libcairo.2.dylib", "/usr/lib/libSystem.B.dylib")
        self.graphviz_contents: dict[str, bytes | tuple[str, str]] = {
            "graphviz/1.0/bin/dot": b"#!/bin/sh\nexit 0\n" if graphviz_wrapper else macho(dependencies),
            "graphviz/1.0/lib/libgvc.6.dylib": macho(dependencies),
            "graphviz/1.0/lib/libgvc.dylib": ("symlink", "libgvc.6.dylib"),
            "graphviz/1.0/lib/graphviz/libgvplugin_core.6.dylib": macho(dependencies),
            "graphviz/1.0/lib/graphviz/config6a": b"libgvplugin_core.6.dylib core {}\n",
        }
        self.cairo_contents = {"cairo/1.0/lib/libcairo.2.dylib": macho(("/usr/lib/libSystem.B.dylib",))}
        self.java_contents: dict[str, bytes | tuple[str, str]] = {
            "jdk-25.0.5.1+1/Contents/Info.plist": b"official bundle metadata",
            "jdk-25.0.5.1+1/Contents/Home/bin/java": macho(("@rpath/libjli.dylib",), ("@executable_path/../lib",)),
            "jdk-25.0.5.1+1/Contents/Home/lib/libjli.dylib": macho(("/usr/lib/libSystem.B.dylib",)),
            "jdk-25.0.5.1+1/Contents/Home/lib/server/libjvm.dylib": macho(("@loader_path/../libjli.dylib",)),
            "jdk-25.0.5.1+1/Contents/Home/lib/modules": b"authentic runtime modules",
            "jdk-25.0.5.1+1/Contents/Home/legal/java.base/LICENSE": b"authentic legal file",
            "jdk-25.0.5.1+1/Contents/Home/legal/java.logging/LICENSE": ("symlink", "../java.base/LICENSE"),
        }
        self.bottles = {"graphviz": archive(self.graphviz_contents), "cairo": archive(self.cairo_contents)}
        self.formulas = {"graphviz": formula("graphviz", self.bottles["graphviz"], ["cairo"]),
                         "cairo": formula("cairo", self.bottles["cairo"], [])}
        self.java_archive = archive(self.java_contents)
        self.java_url = "https://github.com/adoptium/temurin25-binaries/releases/download/jdk-25.0.5.1%2B1/OpenJDK25U-jdk_aarch64_mac_hotspot_25.0.5.1_1.tar.gz"
        self.release: dict[str, object] = {"draft": False, "prerelease": False, "tag_name": "jdk-25.0.5.1+1", "assets": [
            {"name": "OpenJDK25U-jdk_aarch64_mac_hotspot_25.0.5.1_1.tar.gz", "size": len(self.java_archive),
             "browser_download_url": self.java_url, "digest": "sha256:" + digest(self.java_archive)},
        ]}
        self.requests: list[str] = []

    def json(self, url: str) -> dict[str, object]:
        self.requests.append(url)
        if url == JAVA_RELEASE_API:
            return self.release
        name = url.removeprefix(FORMULA_API).removesuffix(".json")
        return self.formulas[name]

    def download(self, url: str) -> bytes:
        if url == self.java_url:
            return self.java_archive
        for name, value in self.formulas.items():
            for tag in ("arm64_tahoe", "arm64_golden_gate"):
                if url == fixture_object(bottle_files(value)[tag])["url"]:
                    return self.bottles[name]
        raise AssertionError(f"unexpected official archive: {url}")

    def proof(self, version: object = "27.2.1") -> HostToolProof:
        proof: object = fetch_official_host_tool_proof(cast(str, version), fetch_json=self.json, fetch_archive=self.download)
        if not isinstance(proof, HostToolProof):
            raise AssertionError("official proof must use the loaded provenance type")
        return proof

    def install(self, base: Path) -> tuple[HostToolProof, Path, Path]:
        base = base.resolve()
        proof = self.proof()
        homebrew = base / "opt/homebrew"
        java_home = base / "temurin/Contents/Home"
        contents = {CELLAR + "/" + path: value for path, value in {**self.graphviz_contents, **self.cairo_contents}.items()}
        def remap(path: str) -> str:
            return str(homebrew) + path.removeprefix("/opt/homebrew") if path.startswith("/opt/homebrew") else path
        mapped = {remap(path): InventoryEntry(entry.kind, entry.mode, remap(entry.value) if entry.kind == "symlink" else entry.value)
                  for path, entry in proof.graphviz_files.items()}
        for original, entry in proof.graphviz_files.items():
            path = Path(remap(original))
            path.parent.mkdir(parents=True, exist_ok=True)
            if entry.kind == "file":
                content = contents[original]
                if not isinstance(content, bytes):
                    raise AssertionError("official regular-file fixture must contain bytes")
                path.write_bytes(content)
                path.chmod(0o644 | entry.mode)
            elif entry.kind == "installer-metadata":
                path.write_bytes(b'{"poured_from_bottle":true,"time":123}')
                path.chmod(0o644)
            else:
                path.symlink_to(remap(entry.value))
        for relative, entry in proof.java_files.items():
            path = java_home / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            if entry.kind == "file":
                content = self.java_contents["jdk-25.0.5.1+1/Contents/Home/" + relative]
                if not isinstance(content, bytes):
                    raise AssertionError("official regular-file fixture must contain bytes")
                path.write_bytes(content)
                path.chmod(0o644 | entry.mode)
            else:
                path.symlink_to(java_home / entry.value)
        return HostToolProof(mapped, proof.java_files, proof.identities, remap(proof.dot_path)), java_home, homebrew / "Cellar"
