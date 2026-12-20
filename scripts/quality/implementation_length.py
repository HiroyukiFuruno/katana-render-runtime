"""リポジトリが管理する実装だけを共通の行数検査に渡す。"""
from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from argparse import Namespace
from pathlib import Path, PurePosixPath
from types import ModuleType
from typing import cast

ROOT = Path(__file__).resolve().parents[2]
SHARED = ROOT / "node_modules/katana-render-validation/scripts/source-quality/file_length.py"
RUNTIME = PurePosixPath("crates/katana-render-runtime")
VENDOR = RUNTIME / "vendor"
SVG = VENDOR / "svg-engine"
DRAWIO = RUNTIME / "src/markdown/drawio_renderer/js_runtime/resources"
TOMLI = PurePosixPath("scripts/release/_tomli")


def _checker() -> ModuleType:
    spec = importlib.util.spec_from_file_location("validation_file_length", SHARED)
    if not spec or not spec.loader:
        raise RuntimeError(f"cannot load {SHARED}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    if module.MAX_LINES != 200:
        raise RuntimeError("expected 200-line policy")
    return module


def _upstream_svg(root: Path, staged: bool) -> set[PurePosixPath]:
    # 既存の移植元一覧を使用し、同じディレクトリ内の自作コードは検査する。
    name = SVG / "PROVENANCE.json"
    if staged:
        present = subprocess.check_output(["git", "ls-files", "--cached", "--", str(name)], cwd=root)
        if not present:
            return set()
        data = subprocess.check_output(["git", "show", f":{name}"], cwd=root)
    else:
        manifest = root / name
        if not manifest.is_file():
            return set()
        data = manifest.read_bytes()
    records = json.loads(data)
    external = {SVG / row["destination"] for row in records["files"]}
    if any(SVG not in p.parents or ".." in p.parts for p in external):
        raise ValueError("invalid SVG library path")
    return external - {SVG / row["destination"] for row in records["localFiles"]}


def external(path: PurePosixPath, svg: set[PurePosixPath]) -> bool:
    if TOMLI in path.parents:
        return True
    if DRAWIO in path.parents:
        return path.suffix == ".js" and (DRAWIO / "shapes") in path.parents
    if SVG in path.parents:
        return path in svg
    if VENDOR / "private-v8" in path.parents:
        return VENDOR / "private-v8/src" in path.parents
    if VENDOR not in path.parents:
        return False
    # 各製品の配布用JavaScriptは版別に格納される。隣接する自作処理は対象に残す。
    library = path.relative_to(VENDOR).parts[0]
    return path.suffix == ".js" and library in {
        "drawio", "mathjax", "mermaid", "mermaid-zenuml", "zenuml-core",
    }


def inspect(options: Namespace, checker: ModuleType) -> int:
    root = Path(options.root).resolve(strict=True)
    staged = options.mode == "staged"
    upstream = _upstream_svg(root, staged)
    counts: dict[Path, int] = {}
    if staged:
        for path, count, _ in checker._index_files(root):
            counts[path] = count
        paths = list(counts)
    else:
        paths = cast(list[Path], checker._full_files(root) if options.mode == "full"
                     else checker._changed_files(root, options.base))
    owned = [p for p in paths if not external(PurePosixPath(p.relative_to(root)), upstream)]
    violations: list[tuple[Path, int]] = (
        [(p, counts[p]) for p in owned if counts[p] > checker.MAX_LINES]
        if staged else checker.find_violations(owned, checker.MAX_LINES)
    )
    for path, count in violations:
        print(f"{path.relative_to(root)}: {count} lines (limit {checker.MAX_LINES})")
    rejected = len(violations)
    print(f"file-length check: {len(owned)} owned, {len(paths)-len(owned)} external, "
          f"{rejected} violations, limit={checker.MAX_LINES}, mode={options.mode}")
    return int(rejected != 0)


def main(argv: list[str]) -> int:
    checker = _checker()
    return inspect(checker.parse_args(argv), checker)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
