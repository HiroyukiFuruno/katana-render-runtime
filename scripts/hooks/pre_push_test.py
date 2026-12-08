from __future__ import annotations

import os
import shutil
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock


SCRIPT = Path(__file__).with_name("pre-push.sh")


class PrePushDispatcherTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary_directory.name)
        self.repository = self.root / "repository"
        self.bin_directory = self.root / "bin"
        self.log = self.root / "order.log"
        self.issue_stdin = self.root / "issue-stdin.log"
        self.issue_arguments = self.root / "issue-arguments.log"
        self.remote_log = self.root / "review-remote.log"
        self.remote_url_log = self.root / "review-remote-url.log"
        self.origin_url = "https://example.test/repository.git"
        self.real_git = shutil.which("git")
        if self.real_git is None:
            raise RuntimeError("git is required")
        self.repository.mkdir()
        self.bin_directory.mkdir()
        subprocess.run(
            ["git", "init", "--initial-branch=master"],
            cwd=self.repository,
            check=True,
            capture_output=True,
            text=True,
        )
        subprocess.run(
            ["git", "remote", "add", "origin", self.origin_url],
            cwd=self.repository,
            check=True,
            capture_output=True,
            text=True,
        )
        subprocess.run(
            [
                "git",
                "-c",
                "user.name=Hook test",
                "-c",
                "user.email=hook@example.test",
                "commit",
                "--allow-empty",
                "-m",
                "fixture",
            ],
            cwd=self.repository,
            check=True,
            capture_output=True,
            text=True,
        )
        self.write_executable(
            "just",
            '#!/bin/sh\nprintf "check:%s:%s\\n" "${GIT_DIR-unset}" "${GIT_WORK_TREE-unset}" >> "$ORDER_LOG"\n'
            'printf "%s\\n" "${REVIEW_REMOTE-unset}" > "$REVIEW_REMOTE_LOG"\n'
            'printf "%s\\n" "${REVIEW_REMOTE_URL-unset}" > "$REVIEW_REMOTE_URL_LOG"\n'
            'if [ "${JUST_CONSUME_STDIN:-0}" = "1" ]; then cat >/dev/null; fi\n'
            'exit "${JUST_EXIT:-0}"\n',
        )
        self.write_executable(
            "python3",
            '#!/bin/sh\n'
            'case "$1" in\n'
            '  scripts/hooks/verify_push_issue.py) printf "issue\\n" >> "$ORDER_LOG"; '
            'printf "%s\\n" "$*" > "$ISSUE_ARGUMENTS_LOG"; cat > "$ISSUE_STDIN_LOG" ;;\n'
            '  scripts/hooks/pre_push_head_guard.py) printf "head-guard\\n" >> "$ORDER_LOG"; '
            'cat >/dev/null ;;\n'
            '  scripts/hooks/release_self_review_gate.py) printf "self-review\\n" >> "$ORDER_LOG" ;;\n'
            '  scripts/hooks/run_locked_command.py) printf "scoped:%s\\n" "$*" >> "$ORDER_LOG" ;;\n'
            '  *) exit 2 ;;\n'
            'esac\nexit 0\n',
        )

    def tearDown(self) -> None:
        self.temporary_directory.cleanup()

    def write_executable(self, name: str, content: str) -> None:
        path = self.bin_directory / name
        path.write_text(content, encoding="utf-8")
        path.chmod(path.stat().st_mode | stat.S_IXUSR)

    def run_dispatcher(
        self,
        *,
        just_exit: int = 0,
        push_input: str = "",
        just_consume_stdin: bool = False,
        dispatcher_arguments: tuple[str, ...] = (),
        target_drift: bool = False,
    ) -> subprocess.CompletedProcess[str]:
        environment = os.environ.copy()
        environment["PATH"] = f"{self.bin_directory}:{environment['PATH']}"
        environment["ORDER_LOG"] = str(self.log)
        environment["ISSUE_STDIN_LOG"] = str(self.issue_stdin)
        environment["ISSUE_ARGUMENTS_LOG"] = str(self.issue_arguments)
        environment["REVIEW_REMOTE_LOG"] = str(self.remote_log)
        environment["REVIEW_REMOTE_URL_LOG"] = str(self.remote_url_log)
        environment["JUST_EXIT"] = str(just_exit)
        environment["JUST_CONSUME_STDIN"] = "1" if just_consume_stdin else "0"
        environment["TARGET_DRIFT"] = "1" if target_drift else "0"
        environment["TARGET_COUNT"] = str(self.root / "target-count")
        return subprocess.run(
            ["bash", str(SCRIPT), *dispatcher_arguments],
            cwd=self.repository,
            env=environment,
            input=push_input,
            capture_output=True,
            text=True,
            check=False,
        )

    def head_sha(self) -> str:
        return subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=self.repository,
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()

    def switch_to_release_verify(self) -> None:
        subprocess.run(
            ["git", "switch", "-c", "release/verify"],
            cwd=self.repository,
            check=True,
            capture_output=True,
            text=True,
        )

    def prepare_os_fix(self) -> tuple[str, str]:
        branch = "release/os-fix-v0.4.27-153"
        subprocess.run(["git", "switch", "-c", branch], cwd=self.repository,
                       check=True, capture_output=True, text=True)
        self.write_executable(
            "git",
            '#!/bin/sh\n'
            'if [ "$1" = "ls-remote" ]; then\n'
            '  count=0; [ ! -f "$TARGET_COUNT" ] || count=$(cat "$TARGET_COUNT")\n'
            '  count=$((count + 1)); printf "%s\\n" "$count" > "$TARGET_COUNT"\n'
            '  if [ "$TARGET_DRIFT" = 1 ] && [ "$count" -gt 1 ]; then\n'
            '    printf "%040d\\trefs/heads/release/v0.4.27\\n" 2\n'
            '  else printf "%040d\\trefs/heads/release/v0.4.27\\n" 1; fi\n'
            'else\n'
            f'  exec "{self.real_git}" "$@"\n'
            'fi\n',
        )
        return branch, self.head_sha()

    def test_os_fix_push_runs_review_and_scoped_check_without_full_check(self) -> None:
        branch, head = self.prepare_os_fix()
        update = f"refs/heads/{branch} {head} refs/heads/{branch} {'0' * 40}\n"
        result = self.run_dispatcher(push_input=update, dispatcher_arguments=("origin", self.origin_url))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.log.read_text().splitlines(), [
            "issue", "head-guard", "self-review",
            "scoped:scripts/hooks/run_locked_command.py -- python3 scripts/hooks/os_limited_fix_check.py "
            f"--base {'0' * 39}1 --head {head}", "head-guard",
        ])
        self.assertEqual(self.issue_stdin.read_text(), update)

    def test_os_fix_rejects_wrong_remote_refs_multiple_updates_and_head(self) -> None:
        branch, head = self.prepare_os_fix()
        good = f"refs/heads/{branch} {head} refs/heads/{branch} {'0' * 40}\n"
        cases = [
            (good, ("upstream", self.origin_url)),
            (good, ("origin", "https://example.test/wrong.git")),
            (good.replace(f"refs/heads/{branch} ", "refs/heads/other ", 1), ("origin", self.origin_url)),
            (f"refs/heads/{branch} {head} refs/heads/other {'0' * 40}\n", ("origin", self.origin_url)),
            (good + good, ("origin", self.origin_url)),
            (good.replace(head, "f" * 40), ("origin", self.origin_url)),
        ]
        for update, arguments in cases:
            with self.subTest(update=update, arguments=arguments):
                result = self.run_dispatcher(push_input=update, dispatcher_arguments=arguments)
                self.assertNotEqual(result.returncode, 0)
                self.assertNotIn("self-review", self.log.read_text())
                self.assertNotIn("check:", self.log.read_text())
                self.log.unlink()

    def test_os_fix_rejects_target_release_head_drift(self) -> None:
        branch, head = self.prepare_os_fix()
        update = f"refs/heads/{branch} {head} refs/heads/{branch} {'0' * 40}\n"
        result = self.run_dispatcher(push_input=update, dispatcher_arguments=("origin", self.origin_url),
                                     target_drift=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("対象release HEADが変わりました", result.stderr)
        lines = self.log.read_text().splitlines()
        self.assertEqual(lines[:3], ["issue", "head-guard", "self-review"])
        self.assertTrue(lines[3].startswith("scoped:"))
        self.assertEqual(len(lines), 4)

    def assert_quality_check_runs(
        self, push_input: str, dispatcher_arguments: tuple[str, ...] = ()
    ) -> None:
        result = self.run_dispatcher(
            push_input=push_input, dispatcher_arguments=dispatcher_arguments
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("check:unset:unset", self.log.read_text(encoding="utf-8"))

    def test_issue_contract_and_head_binding_run_before_and_after_repository_check(self) -> None:
        result = self.run_dispatcher()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            self.log.read_text(encoding="utf-8").splitlines(),
            ["issue", "head-guard", "check:unset:unset", "head-guard"],
        )

    def test_python_selection_supports_both_homebrew_macos_prefixes(self) -> None:
        source = SCRIPT.read_text(encoding="utf-8")
        self.assertIn("for homebrew_bin in /opt/homebrew/bin /usr/local/bin;", source)

    def test_test_python_override_is_preserved(self) -> None:
        result = self.run_dispatcher()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            self.log.read_text(encoding="utf-8").splitlines(),
            ["issue", "head-guard", "check:unset:unset", "head-guard"],
        )

    def test_repository_check_scrubs_the_calling_hook_git_state(self) -> None:
        with mock.patch.dict(
            os.environ,
            {
                "GIT_DIR": str(self.repository / ".git"),
                "GIT_WORK_TREE": str(self.repository),
            },
            clear=False,
        ):
            result = self.run_dispatcher()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            self.log.read_text(encoding="utf-8").splitlines(),
            ["issue", "head-guard", "check:unset:unset", "head-guard"],
        )

    def test_repository_check_failure_stops_after_precheck(self) -> None:
        result = self.run_dispatcher(just_exit=19)
        self.assertEqual(result.returncode, 19)
        self.assertEqual(
            self.log.read_text(encoding="utf-8").splitlines(),
            ["issue", "head-guard", "check:unset:unset"],
        )

    def test_push_updates_survive_repository_check_stdin_consumption(self) -> None:
        update = (
            "refs/heads/topic "
            + "1" * 40
            + " refs/heads/topic "
            + "0" * 40
            + "\n"
        )
        result = self.run_dispatcher(
            push_input=update,
            just_consume_stdin=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.issue_stdin.read_text(encoding="utf-8"), update)
        self.assertEqual(
            self.log.read_text(encoding="utf-8").splitlines(),
            ["issue", "head-guard", "check:unset:unset", "head-guard"],
        )

    def test_release_verify_single_matching_head_push_skips_quality_check(self) -> None:
        self.switch_to_release_verify()
        head = self.head_sha()
        update = f"refs/heads/release/verify {head} refs/heads/release/verify {'0' * 40}\n"
        result = self.run_dispatcher(
            push_input=update,
            dispatcher_arguments=("origin", self.origin_url),
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(self.log.exists())

    def test_release_verify_exceptions_keep_quality_check_for_other_push_shapes(self) -> None:
        self.switch_to_release_verify()
        head = self.head_sha()
        zero = "0" * 40
        cases = (
            f"refs/heads/release/verify {head} refs/heads/release/v0.4.24 {zero}\n",
            f"refs/tags/v0.4.24 {head} refs/tags/v0.4.24 {zero}\n",
            f"refs/heads/release/verify {zero} refs/heads/release/verify {head}\n",
            f"refs/heads/release/verify {head} refs/heads/release/verify {zero}\n"
            f"refs/heads/other {head} refs/heads/other {zero}\n",
            f"refs/heads/release/verify {head} refs/heads/release/verify {zero}\nextra",
        )
        for update in cases:
            with self.subTest(update=update):
                self.assert_quality_check_runs(update, ("origin", self.origin_url))
                self.log.unlink()

    def test_release_verify_push_with_unconfigured_origin_url_keeps_quality_check(self) -> None:
        self.switch_to_release_verify()
        head = self.head_sha()
        update = f"refs/heads/release/verify {head} refs/heads/release/verify {'0' * 40}\n"
        self.assert_quality_check_runs(update, ("origin", "https://example.test/other.git"))

    def test_remote_name_is_forwarded_to_issue_contract(self) -> None:
        result = self.run_dispatcher(
            dispatcher_arguments=("upstream", "https://example.test/repo.git")
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            self.issue_arguments.read_text(encoding="utf-8"),
            "scripts/hooks/verify_push_issue.py --remote upstream --remote-url https://example.test/repo.git\n",
        )
        self.assertEqual(self.remote_log.read_text(encoding="utf-8"), "upstream\n")
        self.assertEqual(self.remote_url_log.read_text(encoding="utf-8"),
                         "https://example.test/repo.git\n")

    def test_url_push_forwards_url_as_both_remote_arguments(self) -> None:
        url = "https://example.test/repo.git"
        result = self.run_dispatcher(dispatcher_arguments=(url, url))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            self.issue_arguments.read_text(encoding="utf-8"),
            f"scripts/hooks/verify_push_issue.py --remote {url} --remote-url {url}\n",
        )

    def test_direct_execution_omits_remote_override(self) -> None:
        result = self.run_dispatcher()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.issue_arguments.read_text(encoding="utf-8"), "scripts/hooks/verify_push_issue.py\n")


if __name__ == "__main__":
    unittest.main()
