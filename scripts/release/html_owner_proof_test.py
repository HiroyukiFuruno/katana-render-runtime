"""Unit tests for the published HTML owner proof verifier."""
from __future__ import annotations

import unittest

import html_owner_proof
import html_owner_proof_fixture as fixture
from html_owner_proof_fixture import HEAD, PULL, RUN, SOURCE, VISUAL_JOB, VISUAL_JOB_STEPS


class HtmlOwnerProofTest(unittest.TestCase):
    def verify_with(self, steps: list[dict[str, object]]) -> None:
        row: dict[str, object] = {"repository": html_owner_proof.REPO, "source_sha": SOURCE}
        html_owner_proof.verify(row, fixture.evidence(), fixture.request(steps))

    def test_accepts_authenticated_reuse(self) -> None:
        self.verify_with(fixture.steps(
            "Checkout exact measurement source",
            "Verify HTML performance evidence regressions",
            "Verify optional local HTML performance evidence",
            "Report local HTML performance evidence",
        ))

    def test_accepts_fresh_full_measurement(self) -> None:
        self.verify_with(fixture.steps(
            "Checkout exact measurement source",
            "Verify HTML performance evidence regressions",
            "Capture all 84 HTML catalog conditions",
            "Verify all 84 HTML images and font identities",
            "Measure all 84 catalog conditions against baseline",
            "Verify paired performance and RSS nonregression",
        ))

    def test_rejects_job_only_success_or_tool_failure(self) -> None:
        for steps in (
            fixture.steps("Checkout exact measurement source", "Verify HTML performance evidence regressions"),
            fixture.steps(
                "Checkout exact measurement source",
                "Verify HTML performance evidence regressions",
                "Capture all 84 HTML catalog conditions",
                "Verify all 84 HTML images and font identities",
                "Measure all 84 catalog conditions against baseline",
                "Verify paired performance and RSS nonregression",
            )[:-1]
            + [{"name": "Verify paired performance and RSS nonregression", "conclusion": "failure"}],
        ):
            with self.subTest(steps=steps), self.assertRaises(ValueError):
                self.verify_with(steps)

    def test_rejects_repository_and_identity_mismatches(self) -> None:
        row: dict[str, object] = {"repository": html_owner_proof.REPO, "source_sha": SOURCE}
        request = fixture.request(fixture.steps(
            "Checkout exact measurement source",
            "Verify HTML performance evidence regressions",
            "Verify optional local HTML performance evidence",
            "Report local HTML performance evidence",
        ))
        cases: list[tuple[str, dict[str, object], dict[str, object]]] = [
            ("repository", {"repository": "other/repo", "source_sha": SOURCE}, fixture.evidence()),
            ("source", {"repository": html_owner_proof.REPO, "source_sha": "d" * 40}, fixture.evidence()),
            ("tree", row, {**fixture.evidence(), "tree": SOURCE}),
            ("pull", row, {**fixture.evidence(), "pull": 0}),
            ("run", row, {**fixture.evidence(), "run": "bad"}),
            ("job", row, {**fixture.evidence(), "job": -1}),
        ]
        for label, candidate_row, evidence in cases:
            with self.subTest(label=label), self.assertRaises(ValueError):
                html_owner_proof.verify(candidate_row, evidence, request)

    def test_rejects_pr_head_tree_and_owner_repository(self) -> None:
        base = fixture.responses(fixture.steps(
            "Checkout exact measurement source",
            "Verify HTML performance evidence regressions",
            "Verify optional local HTML performance evidence",
            "Report local HTML performance evidence",
        ))
        api = html_owner_proof.API
        mutations: list[tuple[str, str, dict[str, object]]] = [
            ("pr source", f"{api}/pulls/{PULL}", {"merged": False}),
            (
                "pr head",
                f"{api}/pulls/{PULL}",
                {
                    "merged": True,
                    "merge_commit_sha": SOURCE,
                    "head": {"sha": SOURCE},
                    "base": {"ref": "main"},
                },
            ),
            (
                "tree",
                f"{api}/git/commits/{SOURCE}",
                {"sha": SOURCE, "tree": {"sha": HEAD}},
            ),
            (
                "owner",
                f"{api}/actions/runs/{RUN}",
                {
                    "path": html_owner_proof.WORKFLOW,
                    "event": "pull_request",
                    "id": RUN,
                    "head_sha": HEAD,
                    "conclusion": "success",
                    "head_repository": {"full_name": "other/repo"},
                },
            ),
        ]
        row: dict[str, object] = {"repository": html_owner_proof.REPO, "source_sha": SOURCE}
        for label, url, value in mutations:
            values = dict(base)
            values[url] = value

            with self.subTest(label=label), self.assertRaises(ValueError):
                html_owner_proof.verify(row, fixture.evidence(), values.__getitem__)

    def test_rejects_invalid_visual_job_identity_or_steps(self) -> None:
        api = html_owner_proof.API
        row: dict[str, object] = {"repository": html_owner_proof.REPO, "source_sha": SOURCE}
        base = fixture.responses(fixture.steps(
            "Checkout exact measurement source",
            "Verify HTML performance evidence regressions",
            "Verify optional local HTML performance evidence",
            "Report local HTML performance evidence",
        ))
        visual_url = f"{api}/actions/jobs/{VISUAL_JOB}"
        cases: list[tuple[str, dict[str, object]]] = [
            ("job name", {"name": "spoofed job"}),
            ("run", {"run_id": RUN + 1}),
            ("head", {"head_sha": SOURCE}),
            ("id", {"id": VISUAL_JOB + 1}),
            ("conclusion", {"conclusion": "failure"}),
        ]
        for index, name in enumerate(VISUAL_JOB_STEPS):
            missing = fixture.steps(*VISUAL_JOB_STEPS)
            missing.pop(index)
            cases.append((f"missing step: {name}", {"steps": missing}))
            skipped = fixture.steps(*VISUAL_JOB_STEPS)
            skipped[index]["conclusion"] = "skipped"
            cases.append((f"skipped step: {name}", {"steps": skipped}))
        for label, changes in cases:
            values = dict(base)
            values[visual_url] = {**base[visual_url], **changes}
            with self.subTest(label=label), self.assertRaises(ValueError):
                html_owner_proof.verify(row, fixture.evidence(), values.__getitem__)

        evidence = {**fixture.evidence(), "visual_job": True}
        with self.assertRaises(ValueError):
            html_owner_proof.verify(row, evidence, base.__getitem__)


if __name__ == "__main__":
    unittest.main()
