"""LinuxのRustキャッシュ復元後、V8の生成物が欠けたプロファイルだけを修復する。"""
from __future__ import annotations

import subprocess
import tomllib
from pathlib import Path

OUTPUTS = (
    Path("obj/librusty_v8.a"),
    Path("src-binding/src_binding_release_x86_64-unknown-linux-gnu.rs"),
)


def restored_targets(root: Path) -> tuple[Path, ...]:
    with (root / "Cargo.toml").open("rb") as stream:
        version = tomllib.load(stream)["workspace"]["package"]["version"]
    if not isinstance(version, str) or not version or "/" in version or "\\" in version:
        raise ValueError("invalid workspace package version")
    target = Path("target")
    return (
        target,
        target / "llvm-cov-target",
        target / "package" / f"katana-render-runtime-{version}" / "target",
    )


def repair(root: Path) -> None:
    # rust-cache は build と .fingerprint を残すが、同階層の gn_out は保存しない。
    # 型検査は Rust のバインディング、リンクは静的ライブラリに依存する。
    for relative in restored_targets(root):
        target = root / relative
        profile = target / "debug"
        if not profile.exists():
            continue
        if not profile.is_dir() or profile.resolve() != profile:
            raise ValueError(f"unexpected build directory: {profile}")
        files = (profile / "gn_out" / name for name in OUTPUTS)
        if not all(path.is_file() and path.stat().st_size > 0 for path in files):
            subprocess.run(
                ["cargo", "clean", "--target-dir", str(relative), "-p", "katana-js-runtime"],
                cwd=root,
                check=True,
            )


if __name__ == "__main__":
    repair(Path.cwd())
