from __future__ import annotations

from pathlib import Path
from html_evidence_authentication import _v3_authenticate_programs
from html_evidence_bundle import Bundle
from html_evidence_epoch_projection import fixed_source_pair
from html_evidence_git import _git_output, git
from html_evidence_program_chain import _require_reviewed_same_binary_program, _v3_program_source
from html_evidence_records import committed_records
from html_evidence_reuse import _verified_reuse_context
from html_evidence_types import GitQuery, JsonObject
from html_evidence_values import _object, _text, require


def _verified_v3_reuse_context(bundle: Bundle, root: Path, measured_head: str,
                               expected: JsonObject, *, git_query: GitQuery | None,
                               memory_policy_version: str | None = None,
                               same_binary_rust: bool = False) -> object:
    from html_performance_source_reuse import _modes

    pair = _object(expected.get("sourcePair"), "v3 source pair")
    require(pair.get("schema") == "krr-html-performance-source-epoch-v3",
            "v3 source reuse requires v3 evidence")
    source = bundle.json(fixed_source_pair(expected)["before"])
    require(source.get("head") == measured_head, "v3 fixed source HEAD differs")
    origin_root = Path(_text(source.get("root"), "v3 source root"))
    require(origin_root == root, "v3 program source root differs")
    fixed = bundle.json(pair["epochContextRef"])
    endpoints = [bundle.json(pair[key]) for key in ("beforeContextRef", "endContextRef")]
    programs = _v3_program_source(root, fixed, endpoints, git_query=git_query,
                                  memory_policy_version=memory_policy_version)
    program_source = _object(fixed.get("programSource"), "v3 program source")
    program_head = _text(program_source.get("head"), "v3 program HEAD")
    raw_tree = _git_output(root, ("ls-tree", "-r", "-z", program_head), git_query=git_query)
    if not isinstance(raw_tree, bytes):
        raise ValueError("v3 program tree differs")
    modes = _modes(raw_tree)
    require(set(programs) <= set(modes), "v3 program modes missing")
    live_head = git(root, "rev-parse", "HEAD", git_query=git_query).strip()
    if same_binary_rust:
        _require_reviewed_same_binary_program(root, live_head, git_query=git_query)
    live_records = committed_records(root, live_head, git_query=git_query)
    live_programs = {path: value for path, value in live_records.items()
                     if path.startswith("scripts/") or path == "Justfile"}
    fixed_items = tuple((name, checksum, size) for name, (checksum, size) in sorted(programs.items()))
    live_items = tuple((name, checksum, size) for name, (checksum, size) in sorted(live_programs.items()))
    _v3_authenticate_programs(root, program_head, fixed_items, ((live_head, live_items),),
                              git_query=git_query, memory_policy_version=memory_policy_version)
    live_tree = _git_output(root, ("ls-tree", "-r", "-z", live_head), git_query=git_query)
    require(isinstance(live_tree, bytes), "current program tree differs")
    if not isinstance(live_tree, bytes):
        raise ValueError("current program tree differs")
    live_modes = _modes(live_tree)
    require(all(modes[path] == live_modes.get(path) for path in programs), "current program mode differs")
    return _verified_reuse_context(
        root, measured_head, git_query=git_query, allow_test_changes=True,
        program_records=live_programs, program_modes={path: live_modes[path] for path in live_programs},
        same_binary_rust=same_binary_rust,
    )


def _v3_origin_and_endpoints(
    bundle: Bundle, root: Path, expected: JsonObject, result: JsonObject,
    before: JsonObject, end: JsonObject, *, git_query: GitQuery | None,
) -> tuple[object, JsonObject]:
    from html_performance_remote_evidence import validate_fixed_epoch_candidate_origin_reader
    from html_performance_source_reuse import SourceReuseContext

    require(before.get("schema") == end.get("schema") == "krr-html-performance-context-epoch-v3",
            "v3 endpoint schema differs")
    origin = _object(before.get("epochOrigin"), "v3 epoch origin")
    require(origin == end.get("epochOrigin"), "v3 epoch origin changed")
    manifest = _object(origin.get("bundleManifest"), "v3 origin bundle manifest")
    artifact = _object(origin.get("artifact"), "v3 origin artifact")
    manifest_path = Path(_text(manifest.get("path"), "v3 origin manifest path"))
    require(manifest_path.is_absolute() and manifest_path.name == "bundle.json",
            "v3 origin manifest path differs")
    bundle.file(manifest)
    bundle.file(artifact)
    fixed = validate_fixed_epoch_candidate_origin_reader(
        bundle, root, manifest, artifact, _text(origin.get("head"), "v3 origin HEAD"),
        git_query=git_query,
    )
    source_pair = fixed_source_pair(expected)
    candidate = _object(_object(expected.get("arms"), "v3 arms").get("candidate"), "v3 candidate")
    require(origin.get("source") == source_pair.get("before")
            and origin.get("snapshot") == source_pair.get("snapshot")
            and origin.get("binarySha256") == fixed.binary_sha256
            and origin.get("lockSha256") == fixed.lock_sha256
            and artifact == candidate.get("build_artifact_ref")
            and candidate.get("binary_sha256") == fixed.binary_sha256
            and candidate.get("source_snapshot_sha256") == fixed.snapshot_sha256
            and candidate.get("lock_sha256") == fixed.lock_sha256,
            "v3 origin source or worker differs")
    source_before = bundle.json(source_pair["before"])
    require(source_before.get("head") == fixed.head, "v3 origin source HEAD differs")
    records = committed_records(root, fixed.head, git_query=git_query)
    current = git(root, "rev-parse", "HEAD", git_query=git_query).strip()
    reuse = SourceReuseContext(fixed.head, current, records, (), True)
    proof = bundle.json(artifact)
    candidate_build: JsonObject = {"head": fixed.head, "binarySha256": fixed.binary_sha256,
        "sourceSnapshotSha256": fixed.snapshot_sha256, "lockSha256": fixed.lock_sha256,
        "buildArtifactSha256": fixed.artifact_sha256,
        "cargoExecutableSha256": fixed.cargo_sha256, "rustcExecutableSha256": fixed.rustc_sha256}
    for key in ("buildEnvironmentSha256", "toolVersions", "cargoConfigPins", "cargoLauncher",
                "rustcLauncher", "guardPython"):
        require(key in proof, "v3 candidate build environment is incomplete")
        candidate_build[key] = proof[key]
    mapping = {"sourceBeforeEqualsEnd": "liveCheckout", "inputsBeforeEqualsEnd": "inputs",
               "registryBeforeEqualsEnd": "registry", "cacheBeforeEqualsEnd": "cache",
               "cacheUnionBeforeEqualsEnd": "cacheUnion", "cacheUnionScopeRestored": "scope",
               "configBeforeEqualsEnd": "config", "preferenceBeforeEqualsEnd": "preference",
               "toolContextBeforeEqualsEnd": "toolContext"}
    for flag, field in mapping.items():
        require(field in before and field in end and type(result.get(flag)) is bool
                and result[flag] == (before[field] == end[field]), "v3 endpoint flag differs")
        if field not in {"liveCheckout", "registry", "cache", "cacheUnion"}:
            require(before[field] == end[field], "v3 runtime endpoint changed")
    require(before.get("workerEnvironment") == end.get("workerEnvironment")
            and before.get("systemWorkers") == end.get("systemWorkers"),
            "v3 worker boundary changed")
    for endpoint in (before, end):
        require(endpoint.get("cacheUnion") == {"registry": endpoint.get("registry"),
                                               "target": endpoint.get("cache")},
                "v3 cache inventory differs")
    return reuse, candidate_build
