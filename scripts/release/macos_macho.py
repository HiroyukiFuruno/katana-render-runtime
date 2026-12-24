"""Inspect Apple Silicon load commands without executing the image."""

from __future__ import annotations

import struct
from typing import NamedTuple

from macos_tool_model import ProvenanceError

MAX_LOAD_COMMANDS = 8192


class NativeImage(NamedTuple):
    dependencies: list[str]
    rpaths: list[str]
    install_name: str | None


def parse_image(content: bytes) -> NativeImage | None:
    magics = {b"\xcf\xfa\xed\xfe": ("<", 32), b"\xfe\xed\xfa\xcf": (">", 32),
              b"\xce\xfa\xed\xfe": ("<", 28), b"\xfe\xed\xfa\xce": (">", 28)}
    if content[:4] == b"\xca\xfe\xba\xbe" and len(content) >= 10:
        # WHY: Java classとfat Mach-Oはmagicが同じだが、classのmajor versionはfat arch数ではない。
        major = struct.unpack_from(">H", content, 6)[0]
        if 45 <= major <= 100:
            return None
    if content[:4] in {b"\xca\xfe\xba\xbe", b"\xbe\xba\xfe\xca", b"\xca\xfe\xba\xbf", b"\xbf\xba\xfe\xca"}:
        raise ProvenanceError("universal native tool archives require an unsupported architecture parser")
    if content[:4] not in magics:
        return None
    endian, header_size = magics[content[:4]]
    if len(content) < header_size:
        raise ProvenanceError("native tool Mach-O header is truncated")
    cpu, _subtype, _kind, count, command_bytes = struct.unpack_from(endian + "IIIII", content, 4)
    if cpu != 0x0100000C or count > MAX_LOAD_COMMANDS or header_size + command_bytes > len(content):
        raise ProvenanceError("native tool Mach-O architecture or load commands are unsupported")
    dependencies: list[str] = []
    rpaths: list[str] = []
    install_name = None
    position = header_size
    dylib_commands = {0xC, 0x18 | 0x80000000, 0x1F | 0x80000000, 0x20, 0x23 | 0x80000000}
    for _ in range(count):
        if position + 8 > header_size + command_bytes:
            raise ProvenanceError("native tool load command is truncated")
        command, size = struct.unpack_from(endian + "II", content, position)
        if size < 8 or size % 4 or position + size > header_size + command_bytes:
            raise ProvenanceError("native tool load command size is invalid")
        if command in {0x6, 0x10, 0x27}:
            raise ProvenanceError("native tool has an unsupported legacy binding or loader environment")
        if command in dylib_commands or command in {0x8000001C, 0xE, 0xD}:
            minimum = 24 if command in dylib_commands or command == 0xD else 12
            if size < minimum:
                raise ProvenanceError("native tool load path command is truncated")
            offset = struct.unpack_from(endian + "I", content, position + 8)[0]
            if not minimum <= offset < size:
                raise ProvenanceError("native tool load path offset is invalid")
            raw = content[position + offset:position + size]
            end = raw.find(b"\0")
            if end < 0:
                raise ProvenanceError("native tool load path is unterminated")
            try:
                path = raw[:end].decode("utf-8")
            except UnicodeError as exc:
                raise ProvenanceError("native tool load path is invalid") from exc
            if not path or "\\" in path:
                raise ProvenanceError("native tool load path is invalid")
            if command == 0xD:
                if install_name is not None or _kind != 6:
                    raise ProvenanceError("native library install name is ambiguous")
                install_name = path
            else:
                (rpaths if command == 0x8000001C else dependencies).append(path)
        position += size
    if position != header_size + command_bytes:
        raise ProvenanceError("native tool load command inventory is inconsistent")
    return NativeImage(dependencies, rpaths, install_name)
