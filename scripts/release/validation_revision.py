"""共通検証の公開mainを解決し、Bunの宣言と実際の解決先を確認する。"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import subprocess

NAME = "katana-render-validation"
OWNER = "yukiyukiyukihiro"
REPOSITORY = f"{OWNER}/{NAME}"
SOURCE = f"github:{REPOSITORY}#"


def parse_main(output: str) -> str:
    match = re.fullmatch(r"([0-9a-f]{40})\trefs/heads/main\n?", output)
    if match is None:
        raise ValueError("shared validation main ref missing or ambiguous")
    return match.group(1)


def main_revision() -> str:
    result = subprocess.run(
        ["git", "ls-remote", "--exit-code", f"https://github.com/{REPOSITORY}.git", "refs/heads/main"],
        capture_output=True, text=True, timeout=60, check=False,
    )
    if result.returncode:
        raise ValueError("cannot resolve shared validation main")
    return parse_main(result.stdout)


def _dependency(data: object) -> object:
    dependencies = data.get("devDependencies") if isinstance(data, dict) else None
    return dependencies.get(NAME) if isinstance(dependencies, dict) else None


def verify(root: Path, lock: dict[str, object], resolved: str) -> None:
    revision = main_revision()
    expected = SOURCE + revision
    package = json.loads((root / "package.json").read_text(encoding="utf-8"))
    workspaces = lock.get("workspaces")
    workspace = workspaces.get("") if isinstance(workspaces, dict) else None
    if (_dependency(package) != expected or _dependency(workspace) != expected
            or resolved != f"{NAME}@{SOURCE}{revision[:7]}"):
        raise ValueError("shared validation main differs from package.json or bun.lock")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["update"])
    parser.parse_args()
    subprocess.run(["bun", "add", "--dev", f"{NAME}@{SOURCE}{main_revision()}"],
                   cwd=Path(__file__).resolve().parents[2], check=True)
