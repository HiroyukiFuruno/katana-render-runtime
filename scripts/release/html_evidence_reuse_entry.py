from __future__ import annotations

from pathlib import Path
from html_evidence_acceptance import _require_formal_release_result
from html_evidence_build_proof import _validate_build_proof
from html_evidence_build_set import _require_measurement_execution_environment, _same_binary_v3_reuse_context, validate_expected_builds
from html_evidence_bundle import Bundle
from html_evidence_git import git, require_no_git_replacements
from html_evidence_program_reuse import _v3_origin_and_endpoints
from html_evidence_reuse import PartialEpochCurrentBuild, _current_build_kwargs, _verified_reuse_context
from html_evidence_types import GitQuery, JsonObject, _memory_policy_kwargs
from html_evidence_values import _object, _objects, _text, digest, require, sha256
from html_evidence_verification import _verify


def _verify_source_reuse_impl(directory: Path, root: Path, measured_manifest_sha256: str,
                        build_directory: Path, build_manifest_sha256: str,
                        build_artifact_path: str, build_artifact_sha256: str, *,
                        git_query: GitQuery | None = None,
                        memory_policy_version: str | None = None) -> JsonObject:
    """旧測定の原本と現HEAD buildを照合し、文書のみの差分を別結果として認定する。"""
    root = root.resolve()
    digest(measured_manifest_sha256)
    digest(build_manifest_sha256)
    digest(build_artifact_sha256)
    require(sha256(directory / "bundle.json") == measured_manifest_sha256,
            "measured bundle manifest SHA differs")
    require(sha256(build_directory / "bundle.json") == build_manifest_sha256,
            "current build bundle manifest SHA differs")
    bundle = Bundle(directory)
    measured_head = _text(bundle.manifest.get("head"), "measured HEAD")
    eligible_head = git(root, "rev-parse", "HEAD", git_query=git_query).strip()
    attempts = _objects(bundle.manifest["attempts"], "viewport attempts")
    first = bundle.json(attempts[0]["expected"]) if attempts else {}
    pair_value = first.get("sourcePair")
    pair = _object(pair_value, "source pair") if pair_value is not None else {}
    is_v3 = pair.get("schema") == "krr-html-performance-source-epoch-v3"
    current_build = PartialEpochCurrentBuild(build_directory, build_manifest_sha256,
                                             build_artifact_path, build_artifact_sha256)
    def source_context() -> object:
        if is_v3:
            require(bool(attempts), "reuse evidence has no attempts")
            return _same_binary_v3_reuse_context(bundle, root, first, bundle.json(attempts[0]["result"]),
                                                 current_build, git_query=git_query,
                                                 memory_policy_version=memory_policy_version)
        return _verified_reuse_context(root, measured_head, git_query=git_query, allow_test_changes=True,
                                       **_memory_policy_kwargs(memory_policy_version))
    context = source_context()
    measured = _verify(directory, root, git_query=git_query, require_catalog=True,
                       reuse_context=context,
                       **_current_build_kwargs(current_build if is_v3 else None),
                       **_memory_policy_kwargs(memory_policy_version))
    _require_formal_release_result(measured)
    if not attempts:
        raise ValueError("reuse evidence has no attempts")
    has_v3 = is_v3 or any(
        _object(bundle.json(attempt["expected"]).get("sourcePair"), "source pair").get("schema")
        == "krr-html-performance-source-epoch-v3" for attempt in attempts[1:]
    )
    if is_v3:
        endpoints = _object(first.get("endpointRefs"), "endpoint references")
        first_result = bundle.json(attempts[0]["result"])
        _, old_build = _v3_origin_and_endpoints(
            bundle, root, first, first_result, bundle.json(endpoints["before"]),
            bundle.json(endpoints["end"]), git_query=git_query,
        )
    else:
        old_build = validate_expected_builds(bundle, root, first, git_query=git_query,
                                             reuse_context=context)["candidate"]
    current_bundle = Bundle(build_directory)
    require(current_bundle.manifest["head"] == eligible_head, "current build bundle HEAD differs")
    build_ref = current_bundle.relative_reference(build_artifact_path, build_artifact_sha256)
    new_build = _validate_build_proof(current_bundle, root, build_ref, "candidate", git_query=git_query)
    for key in ("binarySha256", "lockSha256", "cargoExecutableSha256", "rustcExecutableSha256"):
        require(old_build[key] == new_build[key], "measured and current build differ: " + key)
    from html_performance_source_reuse import SourceReuseContext
    if not isinstance(context, SourceReuseContext):
        raise ValueError("invalid source reuse context")
    if context.artifact_equivalence or context.program_equivalence or has_v3:
        for key in ("buildEnvironmentSha256", "toolVersions", "cargoConfigPins",
                    "cargoLauncher", "rustcLauncher", "guardPython"):
            require(old_build[key] == new_build[key], "measured and current build differ: " + key)
        endpoint = _object(first.get("endpointRefs"), "measurement endpoint refs")
        before = bundle.json(endpoint.get("before"))
        _require_measurement_execution_environment(before)
    require(new_build["head"] == eligible_head and source_context() == context
            and sha256(directory / "bundle.json") == measured_manifest_sha256
            and sha256(build_directory / "bundle.json") == build_manifest_sha256,
            "source changed during reuse validation")
    result: JsonObject = {"measuredHead": measured_head, "eligibleHead": eligible_head,
                          "reuseEligibility": True, "measuredResult": measured}
    if is_v3 or context.artifact_equivalence or context.program_equivalence:
        result.update({"reuseKind": ("binary-bound-product-source-equivalence-v1" if is_v3 else
                                     "program-source-artifact-equivalence-v1"
                                     if context.program_equivalence else
                                     "test-source-artifact-equivalence-v1"),
                       "measuredManifestSha256": measured_manifest_sha256,
                       "currentBuildManifestSha256": build_manifest_sha256,
                       "currentBuildArtifactPath": build_artifact_path,
                       "currentBuildArtifactSha256": build_artifact_sha256,
                       "binarySha256": new_build["binarySha256"]})
    return result


def verify_source_reuse(directory: Path, root: Path, measured_manifest_sha256: str,
                        build_directory: Path, build_manifest_sha256: str,
                        build_artifact_path: str, build_artifact_sha256: str, *,
                        git_query: GitQuery | None = None,
                        memory_policy_version: str | None = None) -> JsonObject:
    root = root.resolve()
    require_no_git_replacements(root, git_query=git_query)
    result = _verify_source_reuse_impl(directory, root, measured_manifest_sha256,
                                       build_directory, build_manifest_sha256,
                                       build_artifact_path, build_artifact_sha256, git_query=git_query,
                                       **({"memory_policy_version": memory_policy_version}
                                          if memory_policy_version is not None else {}))
    require_no_git_replacements(root, git_query=git_query)
    return result
