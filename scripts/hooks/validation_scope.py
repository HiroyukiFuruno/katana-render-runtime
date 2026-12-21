"""Classify Git changes that can be validated without product builds."""

from __future__ import annotations

import argparse
from pathlib import Path
import re
import subprocess
import sys
from collections.abc import Sequence


AUTOMATION_FILES = frozenset(
    {
        ".github/workflows/release-preflight.yml",
        ".github/workflows/release-publish-retry.yml",
        ".github/workflows/release.yml",
        ".github/workflows/os-limited-fix.yml",
        ".github/workflows/test-and-build.yml",
        "docs/release.md",
        "scripts/hooks/check_automation_changes.sh",
        "scripts/hooks/pre-push.sh",
        "scripts/hooks/managed_output_cleanup.py",
        "scripts/hooks/managed_output_contract.py",
        "scripts/hooks/managed_output_fixture.py",
        "scripts/hooks/managed_linux_guardian.py",
        "scripts/hooks/managed_process_lifetime.py",
        "scripts/hooks/managed_process_origin.py",
        "scripts/hooks/managed_process_origin_test.py",
        "scripts/hooks/managed_scratch_cargo.py",
        "scripts/hooks/managed_scratch_cargo_test.py",
        "scripts/hooks/managed_scratch_interruption_test.py",
        "scripts/hooks/managed_scratch_orphan_fixture.py",
        "scripts/hooks/managed_scratch_survivor_test.py",
        "scripts/hooks/managed_validation_output.py",
        "scripts/hooks/managed_validation_output_test.py",
        "scripts/hooks/os_limited_fix_check.py",
        "scripts/hooks/os_limited_fix_check_test.py",
        "scripts/hooks/merge_os_limited_fix.py",
        "scripts/hooks/merge_os_limited_fix_test.py",
        "scripts/hooks/pre_push_test.py",
        "scripts/hooks/validation_scope.py",
        "scripts/hooks/validation_scope_test.py",
        "scripts/release/draft_ci_contract_test.py",
        "scripts/release/html_performance_observer_workflow_test.py",
        "scripts/release/local_html_performance_evidence_test.py",
        "scripts/release/local_macos_evidence.py",
        "scripts/release/local_macos_workflow_contract_test.py",
        "scripts/release/native_coverage_reuse_test.py",
        "scripts/release/os_limited_fix_workflow_test.py",
        "scripts/release/publish-crates.sh",
        "scripts/release/publish_crates_test.py",
        "scripts/release/release_workflow_contract_test.py",
        "scripts/release/verify_ci_quality_evidence_test.py",
        "scripts/release/verify_completed_release_context.py",
        "scripts/release/verify_completed_release_context_test.py",
    }
)
SHA = re.compile(r"[0-9a-f]{40}")

# #157の検証出力ライフサイクル変更だけを限定laneで扱う。
# Justfileや正式証跡producerの任意の将来変更まで認めないよう、変更前後のblobを固定する。
REVIEWED_AUTOMATION_BLOBS = {
    "AGENTS.md": ("2ebb3895520ecb9995227777e437617b3fc92b60", "4306d4757c75d8efbba999f018ec30ac00c0ec7a"),
    "Justfile": ("fb6d85136b7c27baf48aba1e32493036512fa93a", "58f8486a43e13812229ecb2e1f4d0e6881335627"),
    "scripts/mermaid/native_cli_build_producer_test.py": (
        "7aae1296dabc448fb687639443f2a6e4a79fad1d", "bfa702db1ad808ce1647db07daf8647bd457757d"),
    "scripts/mermaid/produce_native_cli_build_receipt.py": (
        "b750b9269d4d457f0a1c3b8409880dddc9440e6a", "c1a6006cd99d59575d0d21e41e095fbf7f74e8b0"),
    "scripts/release/produce_html_performance_evidence.py": (
        "130e87394cbc14d34109480e16898abc63264007", "c0cb233e062759243f7631c83cea7d29fb7a5fb5"),
}


def scope(repo: Path, base: str, head: str) -> str:
    if SHA.fullmatch(base) is None or SHA.fullmatch(head) is None:
        raise ValueError("validation scope requires full base and head SHAs")
    git = ["git", "--no-replace-objects", "-C", str(repo)]
    ancestor = subprocess.run(
        [*git, "merge-base", "--is-ancestor", base, head],
        check=False,
    )
    if ancestor.returncode == 1:
        return "full"
    ancestor.check_returncode()
    raw = subprocess.check_output(
        [*git, "diff", "--raw", "--no-abbrev", "--no-ext-diff", "--no-renames", "-z", base, head, "--"],
    )
    rows = raw.removesuffix(b"\0").split(b"\0")
    if not raw:
        return "full"
    sources: dict[str, bytes] = {}
    for meta, path in zip(rows[::2], rows[1::2], strict=True):
        old_mode, new_mode, old_blob, new_blob, status = meta[1:].split()
        filename = path.decode("utf-8", "surrogateescape")
        if status not in {b"A", b"M"} or new_mode not in {b"100644", b"100755"}:
            return "full"
        if old_mode not in {b"000000", new_mode}:
            return "full"
        reviewed_pair = REVIEWED_AUTOMATION_BLOBS.get(filename)
        if filename not in AUTOMATION_FILES and reviewed_pair != (old_blob.decode("ascii"), new_blob.decode("ascii")):
            return "full"
        if filename.endswith((".py", ".sh", ".yml", ".yaml")):
            sources[filename] = new_blob
    # 依存導入前に判定する軽量CIでも、作業ツリーではなくPRの実装そのものを検査する。
    for name, blob in sources.items():
        content = subprocess.check_output([*git, "cat-file", "blob", blob.decode("ascii")])
        count = len(content.decode("utf-8").splitlines())
        if count > 200:
            raise ValueError(f"{name}: {count} lines (limit 200)")
    return "automation"


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=Path.cwd())
    parser.add_argument("--base", required=True)
    parser.add_argument("--head", required=True)
    args = parser.parse_args(argv)
    try:
        print(scope(args.repo, args.base, args.head))
    except (ValueError, OSError, subprocess.CalledProcessError) as error:
        print(f"validation scope failed: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
