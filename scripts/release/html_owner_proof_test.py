"""Unit tests for the published HTML owner proof verifier."""
from __future__ import annotations

import unittest
from collections.abc import Callable

import html_owner_proof


SOURCE = "a" * 40
HEAD = "b" * 40
TREE = "c" * 40
PULL = 19
RUN = 49855226396
JOB = 153638483597


class HtmlOwnerProofTest(unittest.TestCase):
    def responses(self, steps: list[dict[str, object]]) -> dict[str, object]:
        api = html_owner_proof.API
        return {
            f"{api}/pulls/{PULL}": {
                "merged": True,
                "merge_commit_sha": SOURCE,
                "head": {"sha": HEAD},
                "base": {"ref": "main"},
            },
            f"{api}/git/commits/{SOURCE}": {"sha": SOURCE, "tree": {"sha": TREE}},
            f"{api}/git/commits/{HEAD}": {"sha": HEAD, "tree": {"sha": TREE}},
            f"{api}/actions/runs/{RUN}": {
                "path": html_owner_proof.WORKFLOW,
                "event": "pull_request",
                "id": RUN,
                "head_sha": HEAD,
                "conclusion": "success",
                "head_repository": {"full_name": html_owner_proof.REPO},
            },
            f"{api}/actions/jobs/{JOB}": {
                "name": html_owner_proof.JOB,
                "head_sha": HEAD,
                "id": JOB,
                "run_id": RUN,
                "conclusion": "success",
                "steps": steps,
            },
        }

    def request(self, steps: list[dict[str, object]]) -> Callable[[str], object]:
        values = self.responses(steps)

        def fetch(url: str) -> object:
            return values[url]

        return fetch

    def evidence(self) -> dict[str, object]:
        return {"head": HEAD, "tree": TREE, "pull": PULL, "run": RUN, "job": JOB}

    def steps(self, *names: str) -> list[dict[str, object]]:
        return [{"name": name, "conclusion": "success"} for name in names]

    def verify_with(self, steps: list[dict[str, object]]) -> None:
        row: dict[str, object] = {"repository": html_owner_proof.REPO, "source_sha": SOURCE}
        html_owner_proof.verify(row, self.evidence(), self.request(steps))

    def test_accepts_authenticated_reuse(self) -> None:
        self.verify_with(self.steps(
            "Checkout exact measurement source",
            "Verify HTML performance evidence regressions",
            "Verify optional local HTML performance evidence",
            "Report local HTML performance evidence",
        ))

    def test_accepts_fresh_full_measurement(self) -> None:
        self.verify_with(self.steps(
            "Checkout exact measurement source",
            "Verify HTML performance evidence regressions",
            "Capture all 84 HTML catalog conditions",
            "Verify all 84 HTML images and font identities",
            "Measure all 84 catalog conditions against baseline",
            "Verify paired performance and RSS nonregression",
        ))

    def test_rejects_job_only_success_or_tool_failure(self) -> None:
        for steps in (
            self.steps("Checkout exact measurement source", "Verify HTML performance evidence regressions"),
            self.steps(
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
        request = self.request(self.steps(
            "Checkout exact measurement source",
            "Verify HTML performance evidence regressions",
            "Verify optional local HTML performance evidence",
            "Report local HTML performance evidence",
        ))
        cases: list[tuple[str, dict[str, object], dict[str, object]]] = [
            ("repository", {"repository": "other/repo", "source_sha": SOURCE}, self.evidence()),
            ("source", {"repository": html_owner_proof.REPO, "source_sha": "d" * 40}, self.evidence()),
            ("tree", row, {**self.evidence(), "tree": SOURCE}),
            ("pull", row, {**self.evidence(), "pull": 0}),
            ("run", row, {**self.evidence(), "run": "bad"}),
            ("job", row, {**self.evidence(), "job": -1}),
        ]
        for label, candidate_row, evidence in cases:
            with self.subTest(label=label), self.assertRaises(ValueError):
                html_owner_proof.verify(candidate_row, evidence, request)

    def test_rejects_pr_head_tree_and_owner_repository(self) -> None:
        base = self.responses(self.steps(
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
                html_owner_proof.verify(row, self.evidence(), values.__getitem__)


if __name__ == "__main__":
    unittest.main()
