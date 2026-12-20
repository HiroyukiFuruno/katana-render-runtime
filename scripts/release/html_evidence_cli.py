"""実測paired evidenceを再集計し、公開前の時間・RSS非劣化を検証する。"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path
from html_evidence_acquire import acquire
from html_evidence_bundle import Bundle
from html_evidence_cli_policy import _require_cli_current_memory, _require_cli_memory_v2, _require_cli_memory_v3, _require_cli_memory_v4, _require_cli_memory_v5, _require_cli_retained_memory, _verify_reuse_request_with_policy
from html_evidence_diagnostic import _verify_catalog_diagnostic
from html_evidence_git import git
from html_evidence_reference import validate_candidate_build_proof
from html_evidence_types import _memory_policy_kwargs
from html_evidence_values import _objects, _text, require
from html_evidence_verification import verify


def main() -> int:
    from html_performance_memory_policy import CURRENT_ACCEPTANCE_POLICY_VERSION

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=Path.cwd())
    parser.add_argument("--evidence-dir", type=Path)
    parser.add_argument("--acquire", action="store_true")
    parser.add_argument("--acquire-current-producer", action="store_true")
    parser.add_argument("--repository", default=os.environ.get("GITHUB_REPOSITORY", ""))
    parser.add_argument("--candidate-build-proof")
    parser.add_argument("--build-artifact-sha256")
    parser.add_argument("--bundle-manifest-sha256")
    parser.add_argument("--reuse-request", type=Path)
    for number in (2, 3, 4, 5):
        parser.add_argument(f"--require-memory-policy-v{number}", action="store_true")
    parser.add_argument("--require-current-memory-policy", action="store_true")
    parser.add_argument(
        "--diagnostic-only",
        action="store_true",
        help="verify a catalog-bound diagnostic bundle while retaining acceptance=false",
    )
    args = parser.parse_args()
    if args.evidence_dir is None:
        args.evidence_dir = args.repo.resolve() / "tmp/html-performance-release-evidence"
    try:
        require(not (args.acquire and args.acquire_current_producer), "ambiguous acquisition mode")
        selected = [number for number in (2, 3, 4, 5)
                    if getattr(args, f"require_memory_policy_v{number}")]
        require(len(selected) + args.require_current_memory_policy <= 1,
                "memory policy versions cannot be combined")
        explicit_policy = bool(selected) or args.require_current_memory_policy
        require(not (explicit_policy and (
            args.acquire or args.acquire_current_producer or args.diagnostic_only
            or args.candidate_build_proof is not None or args.build_artifact_sha256 is not None
            or args.bundle_manifest_sha256 is not None)),
            "explicit memory policy requires formal verification, not acquisition or diagnostics")
        require(not (args.reuse_request is not None and (
            args.acquire or args.acquire_current_producer or args.diagnostic_only
            or args.candidate_build_proof is not None or args.build_artifact_sha256 is not None
            or args.bundle_manifest_sha256 is not None)),
            "reuse request cannot be combined with acquisition, diagnostic or candidate build proof")
        require(not (args.diagnostic_only and (args.acquire or args.acquire_current_producer
                                               or args.candidate_build_proof is not None
                                               or args.build_artifact_sha256 is not None
                                               or args.bundle_manifest_sha256 is not None)),
                "diagnostic-only mode cannot be combined with acquisition or candidate build proof")
        require((args.candidate_build_proof is None) == (args.build_artifact_sha256 is None),
                "candidate build proof path/SHA must be provided together")
        if args.reuse_request is not None:
            result = _verify_reuse_request_with_policy(
                args.reuse_request, args.repo.resolve(),
                require_memory_policy_v2=args.require_memory_policy_v2,
                require_memory_policy_v3=args.require_memory_policy_v3,
                require_memory_policy_v4=args.require_memory_policy_v4,
                require_memory_policy_v5=args.require_memory_policy_v5,
                require_current_memory_policy=args.require_current_memory_policy,
            )
            print(json.dumps(result, sort_keys=True))
            return 0
        if args.candidate_build_proof is not None:
            require(args.bundle_manifest_sha256 is not None,
                    "bundle manifest SHA is required for candidate build proof")
            require(not args.acquire and not args.acquire_current_producer,
                    "candidate build proof cannot be combined with acquisition")
            result = validate_candidate_build_proof(args.evidence_dir, args.repo.resolve(),
                args.bundle_manifest_sha256, args.candidate_build_proof, args.build_artifact_sha256)
            print(json.dumps(result, sort_keys=True))
            return 0
        if args.acquire or args.acquire_current_producer:
            result = acquire(args.evidence_dir, args.repo, args.repository, args.acquire_current_producer)
            print(json.dumps(result, sort_keys=True))
            return 0
        elif not args.diagnostic_only:
            manifest_path = args.evidence_dir / "bundle.json"
            request_path = args.evidence_dir / "reuse-request.json"
            if request_path.exists() or request_path.is_symlink():
                manifest_present = manifest_path.exists() or manifest_path.is_symlink()
                use_reuse = not manifest_present
                if manifest_present:
                    manifest = Bundle(args.evidence_dir).manifest
                    _objects(manifest.get("attempts"), "viewport attempts")
                    head = git(args.repo.resolve(), "rev-parse", "HEAD").strip()
                    use_reuse = _text(manifest.get("head"), "bundle HEAD") != head
                if use_reuse:
                    result = _verify_reuse_request_with_policy(
                        request_path, args.repo.resolve(),
                        require_memory_policy_v2=args.require_memory_policy_v2,
                        require_memory_policy_v3=args.require_memory_policy_v3,
                        require_memory_policy_v4=args.require_memory_policy_v4,
                        require_memory_policy_v5=args.require_memory_policy_v5,
                        require_current_memory_policy=args.require_current_memory_policy,
                    )
                    print(json.dumps(result, sort_keys=True))
                    return 0
            acquisition = args.evidence_dir / "acquisition.json"
            if acquisition.exists() or acquisition.is_symlink():
                require(not explicit_policy or args.require_memory_policy_v5 or args.require_current_memory_policy,
                        "explicit memory policy cannot be checked by acquisition")
                current_producer = (os.environ.get("GITHUB_JOB") == "preflight"
                                    and os.environ.get("GITHUB_EVENT_NAME") == "pull_request")
                with tempfile.TemporaryDirectory(prefix="krr-html-performance-revalidate-") as temporary:
                    result = acquire(Path(temporary).resolve() / "evidence", args.repo,
                                     args.repository, current_producer)
                if args.require_memory_policy_v5 or args.require_current_memory_policy:
                    requested = (CURRENT_ACCEPTANCE_POLICY_VERSION if args.require_current_memory_policy
                                 else "html-memory-v5")
                    if result.get("kind") == "owner-local-html-performance":
                        require(result.get("memoryPolicyVersion") == requested
                                and result.get("conditions") == 84,
                                f"acquired maintainer evidence requires {requested} and all 84 conditions")
                    else:
                        _require_cli_retained_memory(result, requested, reused=False)
                print(json.dumps(result, sort_keys=True))
                return 0
        version = (CURRENT_ACCEPTANCE_POLICY_VERSION if args.require_current_memory_policy else
                   f"html-memory-v{selected[0]}" if selected and selected[0] >= 3 else None)
        result = (_verify_catalog_diagnostic(args.evidence_dir, args.repo)
                  if args.diagnostic_only else verify(args.evidence_dir, args.repo,
                      **_memory_policy_kwargs(version)))
        if args.require_memory_policy_v2:
            _require_cli_memory_v2(result, reused=False)
        if args.require_memory_policy_v3:
            _require_cli_memory_v3(result, reused=False)
        if args.require_memory_policy_v4:
            _require_cli_memory_v4(result, reused=False)
        if args.require_memory_policy_v5:
            _require_cli_memory_v5(result, reused=False)
        if args.require_current_memory_policy:
            _require_cli_current_memory(result, reused=False)
        print(json.dumps(result, sort_keys=True))
        return 0
    except (ValueError, KeyError, TypeError, OSError, subprocess.CalledProcessError, zipfile.BadZipFile) as error:
        print(f"HTML performance release gate failed: {error}", file=sys.stderr)
        return 1
