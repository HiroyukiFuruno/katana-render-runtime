"""公開・検査コマンドの検証では、実行せずにリポジトリ内の静的importだけを展開する。"""
from __future__ import annotations

import re
import sys
from pathlib import Path

IMPORT = re.compile(r"import '(scripts/just/[a-z][a-z0-9]*(?:-[a-z0-9]+)*\.just)'")
DIRECTIVE = re.compile(r"^\s*import(?:\?|\s|$)")


def read_justfile(root: Path) -> str:
    base = root.resolve(strict=True)
    visited: set[str] = set()

    def read(name: str) -> str:
        path = base / name
        if name in visited or path.resolve(strict=True) != path or not path.is_file():
            raise ValueError(f"invalid or duplicate Justfile source: {name}")
        visited.add(name)
        return path.read_text(encoding="utf-8")

    lines = []
    for line in read("Justfile").splitlines(keepends=True):
        if not DIRECTIVE.match(line):
            lines.append(line)
            continue
        match = IMPORT.fullmatch(line.rstrip("\n"))
        if not match:
            raise ValueError(f"unsupported Justfile import: {line}")
        body = read(match[1])
        if any(DIRECTIVE.match(item) for item in body.splitlines()):
            raise ValueError(f"nested Justfile import in {match[1]}")
        lines.append(body + "\n")
    return "".join(lines)


if __name__ == "__main__":
    # Rust 側は UTF-8 と LF でレシピの境界を検査する。
    sys.stdout.buffer.write(read_justfile(Path(__file__).resolve().parents[2]).encode("utf-8"))
