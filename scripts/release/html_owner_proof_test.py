"""Unit tests for the published HTML owner proof verifier."""
from __future__ import annotations

import unittest

import html_owner_proof
import html_owner_proof_fixture as fixture
from html_owner_proof_fixture import HEAD, PULL, RUN, SOURCE, VISUAL_JOB, VISUAL_JOB_STEPS


class HtmlOwnerProofTest(unittest.TestCase):
    def verify_with(self, steps: list[dict[str, object]]) -> None:
        row = fixture.release()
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
        row = fixture.release()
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
        row = fixture.release()
        for label, url, value in mutations:
            values = dict(base)
            values[url] = value

            with self.subTest(label=label), self.assertRaises(ValueError):
                html_owner_proof.verify(row, fixture.evidence(), values.__getitem__)

    def test_rejects_invalid_visual_job_identity_or_steps(self) -> None:
        api = html_owner_proof.API
        row = fixture.release()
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


class CompositeOwnerProofTest(unittest.TestCase):
    def verify(self, values: dict[str, dict[str, object]], **extra: object) -> None:
        proof = {**fixture.evidence(), **extra}
        html_owner_proof.verify(fixture.release("0.4.27"), proof, values.__getitem__)

    def test_accepts_reviewed_workflow_with_reuse_or_complete_measurement(self) -> None:
        self.verify(fixture.composite(), verification_job=fixture.LOOKUP)
        self.verify(fixture.composite(fresh=True))

    def test_rejects_mixed_or_incomplete_results(self) -> None:
        with self.assertRaises(ValueError):
            self.verify(fixture.composite())
        for url, changes in fixture.mismatches():
            values = fixture.composite()
            values[url].update(changes)
            with self.subTest(url=url, changes=changes), self.assertRaises(ValueError):
                self.verify(values, verification_job=fixture.LOOKUP)
        values = fixture.composite(fresh=True)
        values[fixture.JOB_URL]["steps"] = fixture.steps(fixture.CAPTURE)
        with self.assertRaises(ValueError):
            self.verify(values)

    def test_rejects_changed_composite_and_skipped_steps(self) -> None:
        values = fixture.composite()
        entries = values[fixture.TREE_URL]["tree"]
        assert isinstance(entries, list)
        for entry in entries:
            original = entry["sha"]
            entry["sha"] = SOURCE
            with self.subTest(path=entry["path"]), self.assertRaises(ValueError):
                self.verify(values, verification_job=fixture.LOOKUP)
            entry["sha"] = original
        for url in (fixture.VISUAL_URL, fixture.LOOKUP_URL, fixture.JOB_URL):
            steps = values[url]["steps"]
            assert isinstance(steps, list)
            steps[-1]["conclusion"] = "skipped"
            with self.subTest(url=url), self.assertRaises(ValueError):
                self.verify(values, verification_job=fixture.LOOKUP)
            steps[-1]["conclusion"] = "success"


if __name__ == "__main__":
    unittest.main()
