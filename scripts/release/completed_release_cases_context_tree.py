from __future__ import annotations

from completed_release_cases_base import TREE, CompletedReleaseContextBase, gate
import subprocess
import tempfile
from pathlib import Path
import tomllib

class CompletedReleaseContextTreeTest(CompletedReleaseContextBase):
    def test_local_committed_tree_and_version_are_bound(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            manifest = (Path(__file__).parents[2] / "Cargo.toml").read_bytes()
            version = tomllib.loads(manifest.decode())["workspace"]["package"]["version"]
            self.assertIsInstance(version, str)
            release = "v" + version
            different_release = "v" + version + "0"
            (root / "Cargo.toml").write_bytes(manifest)

            def git(*args: str) -> str:
                return subprocess.check_output(
                    ["git", "-C", str(root), *args], text=True
                ).strip()

            git("init", "-q", "-b", "master")
            git("add", ".")
            git(
                "-c",
                "user.name=Unit",
                "-c",
                "user.email=unit@example.invalid",
                "commit",
                "-qm",
                "fixture",
            )
            git("update-ref", "refs/remotes/origin/master", "HEAD")
            context = {
                "eligible": "true",
                "sha": git("rev-parse", "HEAD"),
                "tree": git("rev-parse", "HEAD^{tree}"),
                "version": release,
            }
            gate.bind_tree(root, context, version)
            gate.bind_tree(root, context, release)
            with self.assertRaisesRegex(ValueError, "requested"):
                gate.bind_tree(root, context, different_release)
            with self.assertRaisesRegex(ValueError, "local tree"):
                gate.bind_tree(root, {**context, "tree": TREE})
            with self.assertRaisesRegex(ValueError, "Cargo version"):
                gate.bind_tree(root, {**context, "version": different_release})
