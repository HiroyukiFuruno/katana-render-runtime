"""Command-line entry point for the release target gate."""

from __future__ import annotations

import sys

import release_target_core as policy


def main() -> int:
    args = policy.parse_args()
    target = policy.StableVersion.parse(args.target_version)
    required_target = policy.StableVersion.parse(policy.REQUIRED_TARGET_RELEASE)
    if args.print_release_manifest:
        manifest = policy.release_manifest_sha256(args.head_ref)
        if manifest is None:
            print(f"Release target manifest failed: could not calculate {args.head_ref!r}.", file=sys.stderr)
            return 1
        print(manifest)
        return 0
    if args.update_release_manifest:
        snapshot = policy.resolve_head_commit(args.head_ref)
        if target != required_target or snapshot is None or policy.missing_required_commits(snapshot, policy.REQUIRED_RELEASE_SOURCE_COMMITS):
            print("Release target manifest update failed: target must be "
                  f"{required_target.tag()} and head must contain the required release source commit(s).", file=sys.stderr)
            return 1
        try:
            manifest = policy.update_required_release_manifest(snapshot)
        except ValueError as error:
            print(f"Release target manifest update failed: {error}", file=sys.stderr)
            return 1
        print(f"Release target manifest updated: {manifest}.")
        return 0
    latest = policy.StableVersion.parse(args.latest_version) if args.latest_version else (
        policy.latest_github_release(args.repo) or policy.latest_remote_tag(args.remote)
    )
    required_latest = policy.StableVersion.parse(policy.REQUIRED_LATEST_RELEASE)
    if latest not in {required_latest, required_target} or target != required_target:
        latest_text = "no remote release" if latest is None else latest.tag()
        print(f"Release target sanity check failed: expected {required_target.tag()} after "
              f"{required_latest.tag()} or an idempotent retry of {required_target.tag()}, "
              f"resolved {latest_text} and got {target.tag()}.", file=sys.stderr)
        return 1
    missing = policy.missing_required_commits(args.head_ref)
    if missing:
        print("Release target sanity check failed: release branch does not contain "
              f"the required release candidate ancestor(s): {', '.join(missing)}.", file=sys.stderr)
        return 1
    if not policy.release_tree_matches(args.head_ref):
        print("Release target sanity check failed: release branch does not preserve "
              "the required release content manifest. Run `just release-target-manifest-update` "
              "and review the resulting checked-in digest when the release content was intentionally changed.", file=sys.stderr)
        return 1
    print(f"Release target sanity check passed: {target.tag()}.")
    return 0
