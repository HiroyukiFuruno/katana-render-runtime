from __future__ import annotations
import subprocess
from pathlib import Path
from collections.abc import Callable
from release_case import (
    REQUIRED_CANDIDATE_ANCESTORS, VERIFY_RELEASE_TARGET, isolated_git_environment, ReleaseCase,
)


class RejectedTrees(ReleaseCase):
    def assert_rejected_trees(
        self, git: Callable[..., str], repository: Path
    ) -> None:
        invalid_squash = git(
            "commit-tree",
            "release^{tree}",
            "-p",
            f"{VERIFY_RELEASE_TARGET.REQUIRED_RELEASE_BASE}^",
            "-m",
            "release tree without the reviewed default base",
        )
        git("branch", "-f", "invalid", invalid_squash)
        rejected = self.run_check("v0.4.27", "v0.4.26", "invalid", repository)
        self.assertNotEqual(rejected.returncode, 0)
        self.assertIn(REQUIRED_CANDIDATE_ANCESTORS[0], rejected.stderr)

        arbitrary_tree_with_required_base = git(
            "commit-tree",
            f"{VERIFY_RELEASE_TARGET.REQUIRED_RELEASE_BASE}^{{tree}}",
            "-p",
            "release",
            "-m",
            "arbitrary release tree with all required commits",
        )
        git("branch", "-f", "arbitrary-tree", arbitrary_tree_with_required_base)
        for required_commit in REQUIRED_CANDIDATE_ANCESTORS:
            self.assertEqual(
                subprocess.run(
                    [
                        "git",
                        "merge-base",
                        "--is-ancestor",
                        required_commit,
                        "arbitrary-tree",
                    ],
                    cwd=repository,
                    check=False,
                    capture_output=True,
                    text=True,
                    env=isolated_git_environment(),
                ).returncode,
                0,
                required_commit,
            )
        rejected_manifest = self.run_check(
            "v0.4.27", "v0.4.26", "arbitrary-tree", repository
        )
        self.assertNotEqual(rejected_manifest.returncode, 0)
        self.assertIn("required release content manifest", rejected_manifest.stderr)
