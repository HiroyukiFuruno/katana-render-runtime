from __future__ import annotations

import io
import json
import unittest
import zipfile
from functools import partial
from ci_quality_cases_evidence_base import MODULE, REPOSITORY, BASE, HEAD, HEAD_REF, ARTIFACTS_PATH, ARTIFACT_URL, mapping_field, sequence_field, mapping_item, fixture_download, payloads
from ci_quality_cases_evidence_support import SequenceFetcher


class HtmlPhaseArtifactTests(unittest.TestCase):
    def test_accepts_current_generation_authorized_release95_phase(self) -> None:
        responses = payloads()
        ref = "release/v0.4.26"
        mapping_field(mapping_field(responses, "repos/owner/repository/pulls/90"), "head")["ref"] = ref
        with zipfile.ZipFile(io.BytesIO(fixture_download(responses, ARTIFACT_URL))) as bundle:
            evidence = json.loads(bundle.read(MODULE.IMMUTABLE_BASE_EVIDENCE_FILE))
        evidence["html_fidelity"] = MODULE.HTML_POLICY.select_html_policy(
            MODULE.HTML_POLICY.evidence_policy_version(ref), ref,
        )
        self.assertEqual(evidence["html_fidelity"]["phase"], "release95")
        self.assertEqual(evidence["html_fidelity"]["threshold"], 95)
        output = io.BytesIO()
        with zipfile.ZipFile(output, "w") as bundle:
            bundle.writestr(MODULE.IMMUTABLE_BASE_EVIDENCE_FILE, json.dumps(evidence))
        responses[ARTIFACT_URL] = output.getvalue()
        mapping_item(sequence_field(responses[ARTIFACTS_PATH], "artifacts"), 0)["size_in_bytes"] = len(output.getvalue())
        result = MODULE.verify_quality_evidence(SequenceFetcher(responses), partial(fixture_download, responses), repository=REPOSITORY,
            pull_request=90, base_sha=BASE, head_sha=HEAD, head_ref=ref)
        self.assertEqual(result["head_sha"], HEAD)

    def test_current_generation_rejects_wrong_phase_version_threshold_and_source(self) -> None:
        for key, value in (("phase", "interim"), ("version", "0.4.24"), ("threshold", 90), ("source_sha256", "0" * 64), ("policy_sha256", "0" * 64)):
            responses = payloads()
            with zipfile.ZipFile(io.BytesIO(fixture_download(responses, ARTIFACT_URL))) as bundle:
                evidence = json.loads(bundle.read(MODULE.IMMUTABLE_BASE_EVIDENCE_FILE))
            evidence["html_fidelity"][key] = value
            output = io.BytesIO()
            with zipfile.ZipFile(output, "w") as bundle:
                bundle.writestr(MODULE.IMMUTABLE_BASE_EVIDENCE_FILE, json.dumps(evidence))
            responses[ARTIFACT_URL] = output.getvalue()
            mapping_item(sequence_field(responses[ARTIFACTS_PATH], "artifacts"), 0)["size_in_bytes"] = len(output.getvalue())
            with self.assertRaisesRegex(MODULE.EvidenceError, "immutable base evidence"):
                MODULE.verify_quality_evidence(SequenceFetcher(responses), partial(fixture_download, responses), repository=REPOSITORY,
                    pull_request=90, base_sha=BASE, head_sha=HEAD, head_ref=HEAD_REF)

    def test_only_the_explicit_release95_branch_bypasses_the_release_version_branch_shape(self) -> None:
        with self.assertRaisesRegex(MODULE.EvidenceError, "stable release branch"):
            MODULE._validate_inputs(REPOSITORY, 90, BASE, HEAD, "release/html-fidelity-other")
