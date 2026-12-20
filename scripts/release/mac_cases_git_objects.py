from __future__ import annotations

from pathlib import Path
from unittest.mock import patch
import macos_policy
import subprocess
import tempfile

from mac_fixture_api import EVIDENCE
from mac_fixture_base import EvidenceCase


class GitObjectsEvidenceTest(EvidenceCase):
    def test_git_replace_commit_cannot_change_tree_behind_same_clean_head_sha(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            subprocess.run(["git", "init", "-q", str(root)], check=True)
            subprocess.run(["git", "-C", str(root), "config", "user.name", "Test"], check=True)
            subprocess.run(["git", "-C", str(root), "config", "user.email", "test@example.invalid"], check=True)
            tracked = root / "tracked.txt"
            tracked.write_text("base bytes\n", encoding="utf-8")
            subprocess.run(["git", "-C", str(root), "add", "tracked.txt"], check=True)
            subprocess.run(["git", "-C", str(root), "commit", "-qm", "base"], check=True)
            base_head = subprocess.run(
                ["git", "-C", str(root), "rev-parse", "HEAD"], check=True, text=True, capture_output=True,
            ).stdout.strip()
            tracked.write_text("replacement bytes\n", encoding="utf-8")
            subprocess.run(["git", "-C", str(root), "commit", "-qam", "replacement"], check=True)
            replacement_head = subprocess.run(
                ["git", "-C", str(root), "rev-parse", "HEAD"], check=True, text=True, capture_output=True,
            ).stdout.strip()
            subprocess.run(["git", "-C", str(root), "replace", base_head, replacement_head], check=True)
            branch = subprocess.run(
                ["git", "-C", str(root), "branch", "--show-current"], check=True, text=True, capture_output=True,
            ).stdout.strip()
            subprocess.run(["git", "-C", str(root), "update-ref", f"refs/heads/{branch}", base_head], check=True)
            self.assertEqual(subprocess.run(
                ["git", "-C", str(root), "rev-parse", "HEAD"], check=True, text=True, capture_output=True,
            ).stdout.strip(), base_head)
            self.assertEqual(subprocess.run(
                ["git", "-C", str(root), "status", "--porcelain", "--untracked-files=all"],
                check=True, text=True, capture_output=True,
            ).stdout, "")
            with patch.object(macos_policy, "ROOT", root):
                with self.assertRaisesRegex(EVIDENCE.EvidenceError, "Git replacement refs invalidate"):
                    EVIDENCE.head_worktree_bytes_digest(base_head)

    def test_raw_tracked_bytes_reject_clean_smudge_filter_hidden_by_status(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            subprocess.run(["git", "init", "-q", str(root)], check=True)
            subprocess.run(["git", "-C", str(root), "config", "user.name", "Test"], check=True)
            subprocess.run(["git", "-C", str(root), "config", "user.email", "test@example.invalid"], check=True)
            subprocess.run(
                ["git", "-C", str(root), "config", "filter.proof.clean", "sed 's/worktree/blob/g'"], check=True,
            )
            subprocess.run(
                ["git", "-C", str(root), "config", "filter.proof.smudge", "sed 's/blob/worktree/g'"], check=True,
            )
            (root / ".gitattributes").write_text("filtered.txt filter=proof\n", encoding="utf-8")
            (root / "filtered.txt").write_text("worktree bytes\n", encoding="utf-8")
            subprocess.run(["git", "-C", str(root), "add", ".gitattributes", "filtered.txt"], check=True)
            subprocess.run(["git", "-C", str(root), "commit", "-qm", "filtered baseline"], check=True)
            head = subprocess.run(
                ["git", "-C", str(root), "rev-parse", "HEAD"], check=True, text=True, capture_output=True,
            ).stdout.strip()
            with patch.object(macos_policy, "ROOT", root):
                self.assertEqual(EVIDENCE.git_status(), "")
                self.assertEqual(EVIDENCE.run_git("ls-files", "-v"), "H .gitattributes\nH filtered.txt")
                with self.assertRaisesRegex(EVIDENCE.EvidenceError, "tracked worktree bytes differ from HEAD"):
                    EVIDENCE.head_worktree_bytes_digest(head)

    def test_raw_tracked_bytes_reject_gitlinks(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            subprocess.run(["git", "init", "-q", str(root)], check=True)
            subprocess.run(["git", "-C", str(root), "config", "user.name", "Test"], check=True)
            subprocess.run(["git", "-C", str(root), "config", "user.email", "test@example.invalid"], check=True)
            tracked = root / "tracked.txt"
            tracked.write_text("tracked\n", encoding="utf-8")
            subprocess.run(["git", "-C", str(root), "add", "tracked.txt"], check=True)
            subprocess.run(["git", "-C", str(root), "commit", "-qm", "baseline"], check=True)
            head = subprocess.run(
                ["git", "-C", str(root), "rev-parse", "HEAD"], check=True, text=True, capture_output=True,
            ).stdout.strip()
            blob = subprocess.run(
                ["git", "-C", str(root), "rev-parse", "HEAD:tracked.txt"], check=True, text=True, capture_output=True,
            ).stdout.strip()
            subprocess.run(
                ["git", "-C", str(root), "update-index", "--add", "--cacheinfo", f"160000,{blob},submodule"],
                check=True,
            )
            subprocess.run(["git", "-C", str(root), "commit", "-qm", "gitlink"], check=True)
            gitlink_head = subprocess.run(
                ["git", "-C", str(root), "rev-parse", "HEAD"], check=True, text=True, capture_output=True,
            ).stdout.strip()
            with patch.object(macos_policy, "ROOT", root):
                self.assertNotEqual(head, gitlink_head)
                with self.assertRaisesRegex(EVIDENCE.EvidenceError, "gitlinks or unsupported"):
                    EVIDENCE.head_worktree_bytes_digest(gitlink_head)
