from __future__ import annotations

import subprocess
from pathlib import Path

import html_performance_source_reuse as reuse


def git(root: Path, *args: str) -> str:
    return subprocess.check_output(["git", "-C", str(root), *args], text=True)


def historical_reuse_endpoint(root: Path, path: str) -> bytes:
    historical = {
        "scripts/release/html_performance_source_reuse_test.py": reuse.SAME_BINARY_REVIEWED_BASE,
        "scripts/release/html_performance_epoch_reuse_test.py": "e1bc9abde2507fdbd6cee7cd66306506aa7b4399",
        "scripts/drawio/candidate-svg-rasterize.ts": "e1bc9abde2507fdbd6cee7cd66306506aa7b4399",
    }
    if revision := historical.get(path):
        return subprocess.check_output(["git", "-C", str(root), "show", revision + ":" + path])
    return (root / path).read_bytes()


# 承認済み移行の正例を現行checkerの変更から分離する。
REVIEWED_MIGRATION_HEAD = "9d26f49139f2a073ddd699fd415c9760d214e84f"


def _reviewed_resource_reuse_test(repository: Path, child: str) -> bytes:
    # 証跡の再利用で承認した当時のテストを、現在の編集から分離する。
    revision = "22f54a4365f4ddd2c8091592de3c10e2f1c07165"
    return subprocess.check_output(["git", "-C", str(repository), "show", revision + ":" + child])
