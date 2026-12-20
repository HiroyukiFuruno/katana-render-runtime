from __future__ import annotations

import importlib.util
import io
import json
import zipfile
from pathlib import Path


MODULE_PATH = Path(__file__).with_name("verify_ci_quality_evidence.py")
SPEC = importlib.util.spec_from_file_location("verify_ci_quality_evidence", MODULE_PATH)
assert SPEC and SPEC.loader
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


REPOSITORY = "owner/repository"
BASE = "b" * 40
HEAD = "a" * 40
HEAD_REF = "release/v0.4.22"
RUN_ID = 123
PINNED_SETUP_UV_STEP = "uses: astral-sh/setup-uv@36300bab3f61b84e19f32b6bd26b7897f3c7e951"


WORKFLOW_RUNS_PATH = (
    "repos/owner/repository/actions/workflows/test-and-build.yml/"
    f"runs?event=pull_request&head_sha={HEAD}&per_page=100&page=1"
)
ARTIFACTS_PATH = "repos/owner/repository/actions/runs/123/artifacts?per_page=100&page=1"
ARTIFACT_URL = "https://api.github.com/artifacts/789"


def object_mapping(value: object) -> dict[str, object]:
    if not isinstance(value, dict) or any(not isinstance(key, str) for key in value):
        raise AssertionError("fixture value must be a string-keyed object")
    return value


def object_sequence(value: object) -> list[object]:
    if not isinstance(value, list):
        raise AssertionError("fixture value must be an array")
    return value


def mapping_field(value: object, key: str) -> dict[str, object]:
    return object_mapping(object_mapping(value)[key])


def sequence_field(value: object, key: str) -> list[object]:
    return object_sequence(object_mapping(value)[key])


def mapping_item(value: object, index: int) -> dict[str, object]:
    return object_mapping(object_sequence(value)[index])


def integer_field(value: object, key: str) -> int:
    item = object_mapping(value)[key]
    if not isinstance(item, int) or isinstance(item, bool):
        raise AssertionError(f"fixture field {key} must be an integer")
    return item


def string_mapping(value: object) -> dict[str, str]:
    mapping = object_mapping(value)
    result: dict[str, str] = {}
    for key, item in mapping.items():
        if not isinstance(item, str):
            raise AssertionError("fixture result must contain only string values")
        result[key] = item
    return result


def fixture_download(responses: dict[str, object], url: str) -> bytes:
    body = responses[url]
    if not isinstance(body, bytes):
        raise AssertionError(f"fixture download is not bytes: {url}")
    return body


def run_imported_main() -> int:
    result: object = MODULE.main()
    if not isinstance(result, int) or isinstance(result, bool):
        raise AssertionError("fixture main result must be an integer exit status")
    return result


def historical_run_pages() -> tuple[dict[str, object], dict[str, object]]:
    return (
        {
            "total_count": 101,
            "workflow_runs": [{"id": index, "head_sha": "c" * 40} for index in range(100)],
        },
        {
            "total_count": 102,
            "workflow_runs": [{"id": index, "head_sha": "c" * 40} for index in range(100, 102)],
        },
    )


def immutable_base_evidence_archive(
    *, base_sha: str = BASE, head_sha: str = HEAD, run_id: int = RUN_ID, run_attempt: int = 1
) -> bytes:
    payload = json.dumps(
        {"schema": 2, "run_id": run_id, "run_attempt": run_attempt, "base_sha": base_sha, "head_sha": head_sha,
         "html_fidelity": MODULE.HTML_POLICY.select_html_policy("0.4.22", HEAD_REF)},
        sort_keys=True, separators=(",", ":"),
    ).encode("utf-8")
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as bundle:
        bundle.writestr(MODULE.IMMUTABLE_BASE_EVIDENCE_FILE, payload)
    return output.getvalue()

def payloads() -> dict[str, object]:
    pull = {
        "number": 90,
        "state": "open",
        "base": {"sha": BASE, "ref": "master", "repo": {"full_name": REPOSITORY}},
        "head": {"sha": HEAD, "ref": HEAD_REF, "repo": {"full_name": REPOSITORY}},
    }
    steps = [
        {"name": name, "status": "completed", "conclusion": "success"}
        for name in MODULE.REQUIRED_STEPS
    ]
    run = {
        "id": RUN_ID,
        "run_attempt": 1,
        "run_started_at": "2026-10-01T12:00:00Z",
        "event": "pull_request",
        "path": MODULE.WORKFLOW_PATH,
        "head_sha": HEAD,
        "status": "completed",
        "conclusion": "success",
        "repository": {"full_name": REPOSITORY},
        "pull_requests": [{"number": 90, "base": {"sha": BASE}, "head": {"sha": HEAD}}],
    }
    job = {
        "id": 456,
        "run_id": RUN_ID,
        "name": MODULE.JOB_NAME,
        "status": "completed",
        "conclusion": "success",
        "steps": steps,
    }
    return {
        "repos/owner/repository/pulls/90": pull,
        WORKFLOW_RUNS_PATH: {
            "total_count": 1,
            "workflow_runs": [run],
        },
        ARTIFACTS_PATH: {
            "total_count": 1,
            "artifacts": [{
                "id": 789,
                "name": "ci-quality-evidence-123-1",
                "expired": False,
                "size_in_bytes": len(immutable_base_evidence_archive()),
                "archive_download_url": ARTIFACT_URL,
            }],
        },
        ARTIFACT_URL: immutable_base_evidence_archive(),
        "repos/owner/repository/actions/runs/123/jobs?per_page=100&page=1": {
            "total_count": 1,
            "jobs": [job],
        },
    }
