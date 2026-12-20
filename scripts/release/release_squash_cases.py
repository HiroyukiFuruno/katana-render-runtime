from __future__ import annotations

import os
import subprocess
import tempfile
from pathlib import Path
from unittest.mock import patch

from release_case import (
    REQUIRED_RELEASE_COMMITS,
    REQUIRED_CANDIDATE_ANCESTORS,
    isolated_git_environment,
)


from release_rejected_trees import RejectedTrees


class SquashTests(RejectedTrees):
    def test_rejects_equivalent_squash_candidate_missing_required_release_commits(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            temporary_root = Path(temporary_directory)
            repository = temporary_root / "candidate"
            fresh_origin = temporary_root / "fresh-origin.git"
            fresh_repository = temporary_root / "fresh-candidate"
            isolation_parent = temporary_root / "pre-push-parent.git"
            inherited_work_tree = temporary_root / "inherited-work-tree"

            repository.mkdir()
            subprocess.run(
                ["git", "init", "--bare", "-q", str(isolation_parent)],
                check=True,
                capture_output=True,
                text=True,
                env=isolated_git_environment(),
            )
            source_repository = Path(self.source_git("rev-parse", "--show-toplevel"))
            source_config_before = self.source_git("config", "--local", "--null", "--list")
            source_head_before = self.source_git("rev-parse", "HEAD")
            source_refs_before = self.source_git(
                "for-each-ref", "--format=%(refname) %(objectname)", "refs/heads"
            )
            parent_config_before = (isolation_parent / "config").read_bytes()
            parent_refs_before = subprocess.run(
                [
                    "git",
                    f"--git-dir={isolation_parent}",
                    "for-each-ref",
                    "--format=%(refname) %(objectname)",
                    "refs/heads",
                ],
                check=True,
                capture_output=True,
                text=True,
                env=isolated_git_environment(),
            ).stdout

            def git(*args: str) -> str:
                return subprocess.run(
                    ["git", *args],
                    cwd=repository,
                    check=True,
                    capture_output=True,
                    text=True,
                    env=isolated_git_environment(),
                ).stdout.strip()

            with patch.dict(
                os.environ,
                {
                    "GIT_DIR": str(isolation_parent),
                    "GIT_WORK_TREE": str(inherited_work_tree),
                    "GIT_COMMON_DIR": str(isolation_parent),
                    "GIT_INDEX_FILE": str(isolation_parent / "index"),
                    "GIT_OBJECT_DIRECTORY": str(isolation_parent / "objects"),
                    "GIT_ALTERNATE_OBJECT_DIRECTORIES": str(isolation_parent / "objects"),
                    "GIT_CONFIG_GLOBAL": str(isolation_parent / "config"),
                },
            ):
                git("init", "-q")
                git("config", "user.email", "release-test@example.invalid")
                git("config", "user.name", "Release Target Test")
                git(
                    "fetch",
                    "-q",
                    str(source_repository),
                    f"{source_head_before}:refs/heads/release",
                )
                squash = git(
                    "commit-tree",
                    # Model GitHub's squash merge: the candidate retains the
                    # reviewed default base but not the PR source commit.
                    "release^{tree}",
                    "-p",
                    REQUIRED_CANDIDATE_ANCESTORS[0],
                    "-m", "actual release tree as a squash",
                )
                git("branch", "-f", "candidate", squash)
                source_head = self.source_git("rev-parse", "HEAD")
                subprocess.run(
                    ["git", "init", "--bare", "-q", str(fresh_origin)],
                    check=True,
                    capture_output=True,
                    text=True,
                    env=isolated_git_environment(),
                )
                git("push", "-q", str(fresh_origin), "candidate:refs/heads/candidate")
                clone = subprocess.run(
                    [
                        "git",
                        "clone",
                        "-q",
                        "--no-local",
                        "--branch",
                        "candidate",
                        str(fresh_origin),
                        str(fresh_repository),
                    ],
                    check=False,
                    capture_output=True,
                    text=True,
                    env=isolated_git_environment(),
                )
                self.assertEqual(clone.returncode, 0, clone.stderr)

                def fresh_git(*args: str) -> subprocess.CompletedProcess[str]:
                    return subprocess.run(
                        ["git", *args],
                        cwd=fresh_repository,
                        check=False,
                        capture_output=True,
                        text=True,
                        env=isolated_git_environment(),
                    )

                self.assertNotEqual(
                    fresh_git("cat-file", "-e", f"{source_head}^{{commit}}").returncode,
                    0,
                )
                self.assertNotEqual(
                    fresh_git(
                        "cat-file", "-e", f"{REQUIRED_RELEASE_COMMITS[0]}^{{commit}}"
                    ).returncode,
                    0,
                )

                rejected_squash = self.run_check(
                    "v0.4.27", "v0.4.26", "HEAD", fresh_repository
                )
                self.assertNotEqual(rejected_squash.returncode, 0)
                self.assertIn(REQUIRED_RELEASE_COMMITS[0], rejected_squash.stderr)

                self.assert_rejected_trees(git, repository)

            self.assertEqual(
                self.source_git("config", "--local", "--null", "--list"),
                source_config_before,
            )
            self.assertEqual(self.source_git("rev-parse", "HEAD"), source_head_before)
            self.assertEqual(
                self.source_git(
                    "for-each-ref", "--format=%(refname) %(objectname)", "refs/heads"
                ),
                source_refs_before,
            )
            self.assertEqual((isolation_parent / "config").read_bytes(), parent_config_before)
            self.assertEqual(
                subprocess.run(
                    [
                        "git",
                        f"--git-dir={isolation_parent}",
                        "for-each-ref",
                        "--format=%(refname) %(objectname)",
                        "refs/heads",
                    ],
                    check=True,
                    capture_output=True,
                    text=True,
                    env=isolated_git_environment(),
                ).stdout,
                parent_refs_before,
            )
