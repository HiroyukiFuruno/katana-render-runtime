from __future__ import annotations

import os
from pathlib import PurePosixPath

from macos_macho import NativeImage, parse_image
from macos_tool_model import JAVA_ANCHOR, InventoryEntry, ProvenanceError

def _native_dependencies(content: bytes) -> tuple[list[str], list[str]] | None:
    image = parse_image(content)
    return None if image is None else (image.dependencies, image.rpaths)


def _loaded_jvm(files: dict[str, InventoryEntry], natives: dict[str, NativeImage], executable: str) -> str | None:
    if executable != JAVA_ANCHOR + "/bin/java":
        return None
    # JavaとJNIはこの実体を先にロードする。dyldは既ロードのinstall nameをrpath探索より先に照合する。
    path = JAVA_ANCHOR + "/lib/server/libjvm.dylib"
    ident = "@rpath/libjvm.dylib"
    owners = [key for key, value in natives.items() if value.install_name == ident]
    if not owners:
        return None
    if owners != [path] or resolve_inventory_path(files, path) != path:
        raise ProvenanceError("JVM install name does not uniquely identify the verified runtime")
    return path


def resolve_inventory_path(files: dict[str, InventoryEntry], path: str) -> str:
    current = path
    seen: set[str] = set()
    for _ in range(64):
        if current in seen:
            raise ProvenanceError("official inventory contains a link cycle")
        seen.add(current)
        entry = files.get(current)
        if entry is not None and entry.kind == "file":
            return current
        if entry is not None and entry.kind == "symlink":
            current = entry.value
            continue
        aliases = [key for key, value in files.items() if value.kind == "symlink" and current.startswith(key + "/")]
        if not aliases:
            raise ProvenanceError("native dependency is outside the authenticated inventory")
        alias = max(aliases, key=len)
        current = files[alias].value + current[len(alias):]
    raise ProvenanceError("official inventory link chain exceeds its bound")


def _normal_path(path: str) -> str:
    if not path.startswith("/"):
        raise ProvenanceError("native dependency path is not absolute")
    normalized = os.path.normpath(path)
    if "\x00" in normalized or "\\" in normalized:
        raise ProvenanceError("native dependency path is invalid")
    return normalized


def _expand_loader(path: str, owner: str, executable: str) -> str:
    for token, base in (("@loader_path", str(PurePosixPath(owner).parent)),
                        ("@executable_path", str(PurePosixPath(executable).parent))):
        if path == token or path.startswith(token + "/"):
            return _normal_path(base + path[len(token):])
    return _normal_path(path)


def _verify_native_closure(
    files: dict[str, InventoryEntry], natives: dict[str, NativeImage], executable: str,
) -> None:
    executable = resolve_inventory_path(files, executable)
    if executable not in natives:
        raise ProvenanceError("official native tool executable is not an Apple Silicon Mach-O binary")
    jvm = _loaded_jvm(files, natives, executable)
    executable_rpaths = natives[executable].rpaths
    roots = {entry.value for path, entry in files.items() if path.startswith("/opt/homebrew/opt/") and entry.kind == "symlink"}
    if any(path.startswith(JAVA_ANCHOR + "/") for path in files):
        roots.add(JAVA_ANCHOR)
    for owner, (dependencies, rpaths, _) in natives.items():
        for dependency in dependencies:
            if dependency.startswith("/usr/lib/") or dependency.startswith("/System/Library/"):
                if _normal_path(dependency) != dependency:
                    raise ProvenanceError("native OS dependency path is not canonical")
                continue
            if dependency.startswith("@rpath/"):
                bases = [_expand_loader(path, owner, executable) for path in rpaths]
                bases += [_expand_loader(path, executable, executable) for path in executable_rpaths]
                candidates = [_normal_path(base + dependency.removeprefix("@rpath")) for base in bases]
            else:
                candidates = [_expand_loader(dependency, owner, executable)]
            preloaded = (jvm is not None and dependency == "@rpath/libjvm.dylib"
                         and owner.startswith(JAVA_ANCHOR + "/lib/")
                         and owner not in {jvm, JAVA_ANCHOR + "/lib/libjli.dylib"})
            matched = preloaded
            for candidate in candidates:
                # WHY: 後方の真正な候補があっても、先行する未認証rpathから別libraryをloadできる。
                mapped = candidate
                seen_aliases: set[str] = set()
                for _ in range(64):
                    aliases = [key for key, value in files.items() if value.kind == "symlink"
                               and (mapped == key or mapped.startswith(key + "/"))]
                    if not aliases:
                        break
                    alias = max(aliases, key=len)
                    if alias in seen_aliases:
                        raise ProvenanceError("native dependency alias contains a cycle")
                    seen_aliases.add(alias)
                    mapped = files[alias].value + mapped[len(alias):]
                else:
                    raise ProvenanceError("native dependency alias exceeds its bound")
                if mapped.startswith("/usr/lib/") or mapped.startswith("/System/Library/"):
                    matched = True
                    continue
                if not any(mapped == root or mapped.startswith(root + "/") for root in roots):
                    raise ProvenanceError("native tool has an unclassified library search path")
                try:
                    resolved = resolve_inventory_path(files, candidate)
                except ProvenanceError:
                    continue
                if preloaded and resolved != jvm:
                    raise ProvenanceError("JVM search path shadows the verified runtime")
                if resolved in natives:
                    matched = True
            if not matched:
                raise ProvenanceError("native tool loads an unclassified external dependency")
