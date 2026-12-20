from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path
from unittest.mock import patch
from local_review_state import ReviewError, command, issue_context
from local_review_cases_origin import OriginFixture


class SshTransportTest(OriginFixture):
    def test_invalid_ssh_origins_are_rejected_before_github_api_call(self) -> None:
        invalid_origins = (
            "ssh://git@not-github.example/HiroyukiFuruno/katana-render-runtime.git",
            "ssh://git@github.com/OtherOwner/katana-render-runtime.git",
            "ssh://git@github.com/HiroyukiFuruno/nested/katana-render-runtime.git",
            "ssh://other@github.com/HiroyukiFuruno/katana-render-runtime.git",
            "ssh://git:secret@github.com/HiroyukiFuruno/katana-render-runtime.git",
            "ssh://git@github.com:2222/HiroyukiFuruno/katana-render-runtime.git",
            "ssh://git@github.com/HiroyukiFuruno/katana-render-runtime.git?query=1",
            "ssh://git@github.com/HiroyukiFuruno/katana-render-runtime.git#fragment",
            "ssh://git@github.com/HiroyukiFuruno/katana-render-runtime.git?",
            "ssh://git@github.com/HiroyukiFuruno/katana-render-runtime.git#",
            "ssh://git@github.com:/HiroyukiFuruno/katana-render-runtime.git",
            "ssh://git@github.com/HiroyukiFuruno/katana-render-runtime.git%0a",
            "ssh://git@github.com/HiroyukiFuruno/katana-render-runtime.git%00",
            "ssh://git@not-github%2eexample/HiroyukiFuruno/katana-render-runtime.git",
            "ssh://g%69t@github.com/Other%4fwner/katana-render-runtime.git",
            "ssh://other%40git@github.com/HiroyukiFuruno/katana-render-runtime.git",
            "ssh://git%3apassword@github.com/HiroyukiFuruno/katana-render-runtime.git",
            "ssh://git@github.com:%32%32%32%32/HiroyukiFuruno/katana-render-runtime.git",
            "ssh://git@github.com/HiroyukiFuruno%2fnested%2fkatana-render-runtime.git",
            "ssh://git@github.com/HiroyukiFuruno/katana-render%252druntime.git",
            "ssh://git@github.com/HiroyukiFuruno/katana-render-runtime.git%3f",
            "ssh://git@github.com/HiroyukiFuruno/katana-render-runtime.git%23",
            "ssh://git@github.com%3a/HiroyukiFuruno/katana-render-runtime.git",
            "ssh://g%2569t@github.com/HiroyukiFuruno/katana-render-runtime.git",
            "ssh://git%40github.com/HiroyukiFuruno/katana-render-runtime.git",
            "ssh://git@github.com%2fHiroyukiFuruno/katana-render-runtime.git",
            "ssh://git@github.com/HiroyukiFuruno/katana-render-runtime.git%FF",
            "ssh://git@github.com/HiroyukiFuruno/katana-render-runtime.git%G1",
        )
        for origin in invalid_origins:
            with self.subTest(origin=origin), self.invalid_origin_git_fixture(
                origin, add_remote=True
            ) as (root, gh_calls):
                with self.assertRaisesRegex(ReviewError, "GitHub repository|scoped"):
                    issue_context(root, [89])
                self.assertFalse(gh_calls)

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            gh_calls = []

            def malformed_remote(
                arguments: list[str], cwd: Path, input_bytes: bytes | None = None
            ) -> str:
                if arguments == ["git", "remote", "get-url", "origin"]:
                    return "ssh://git@[github.com/HiroyukiFuruno/katana-render-runtime.git\n"
                if arguments[0] == "gh":
                    gh_calls.append(arguments)
                    return "{}"
                return command(arguments, cwd, input_bytes)

            with patch("local_review_state.command", side_effect=malformed_remote):
                with self.assertRaisesRegex(ReviewError, "GitHub repository"):
                    issue_context(root, [89])
            self.assertFalse(gh_calls)

        invalid_remote_outputs = (
            "ssh://git@github\t.com/HiroyukiFuruno/katana-render-runtime.git\n",
            "ssh://git@github.com/HiroyukiFuruno/\r\nkatana-render-runtime.git\n",
            "\tssh://git@github.com/HiroyukiFuruno/katana-render-runtime.git\n",
            "\rssh://git@github.com/HiroyukiFuruno/katana-render-runtime.git\n",
            " ssh://git@github.com/HiroyukiFuruno/katana-render-runtime.git\n",
            "ssh://git@github.com/HiroyukiFuruno/katana-render-runtime.git\t\n",
            "ssh://git@github.com/HiroyukiFuruno/katana-render-runtime.git\r\n",
            "ssh://git@github.com/HiroyukiFuruno/katana-render-runtime.git \n",
            "ssh://git@github.com/HiroyukiFuruno/katana-render-runtime.git\x00\n",
            "ssh://git@github.com/HiroyukiFuruno/katana-render-runtime.git\x7f\n",
        )
        for remote_output in invalid_remote_outputs:
            with self.subTest(remote_output=repr(remote_output)), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                gh_calls = []

                def injected_git_output(
                    arguments: list[str], cwd: Path, input_bytes: bytes | None = None,
                    remote: str = remote_output, calls: list[list[str]] = gh_calls,
                ) -> str:
                    if arguments == ["git", "remote", "get-url", "origin"]:
                        return remote
                    if arguments[0] == "gh":
                        calls.append(arguments)
                        return "{}"
                    return command(arguments, cwd, input_bytes)

                # NUL は Git 設定へ保存できないため、command 出力の境界で検証する。
                with patch("local_review_state.command", side_effect=injected_git_output):
                    with self.assertRaisesRegex(ReviewError, "GitHub repository|scoped"):
                        issue_context(root, [89])
                self.assertFalse(gh_calls)

    def test_real_git_control_char_origins_are_rejected_before_github_api_call(self) -> None:
        invalid_origins = (
            "ssh://git@github.com/HiroyukiFuruno/katana-render-runtime.git\r",
            "ssh://git@github.com/HiroyukiFuruno/\r\nkatana-render-runtime.git",
        )
        for origin in invalid_origins:
            with self.subTest(origin=repr(origin)), self.invalid_origin_git_fixture(
                origin
            ) as (root, gh_calls):
                git_arguments = ["git", "remote", "get-url", "origin"]
                rtk = shutil.which("rtk")
                if rtk is not None:
                    git_arguments = [rtk, "proxy", *git_arguments]
                raw_stdout = subprocess.run(git_arguments, cwd=root, capture_output=True,
                                            check=True, text=False).stdout
                normalized_stdout = subprocess.run(git_arguments, cwd=root, capture_output=True,
                                                   check=True, text=True).stdout
                if origin.endswith("\r"):
                    self.assertTrue(raw_stdout.endswith(b".git\r\n"))
                    self.assertTrue(normalized_stdout.endswith(".git\n"))
                    self.assertFalse(normalized_stdout.endswith(".git\r\n"))
                else:
                    self.assertIn(b"/\r\nkatana-render-runtime.git\n", raw_stdout)
                    self.assertIn("/\nkatana-render-runtime.git\n", normalized_stdout)
                    self.assertNotIn("/\r\nkatana-render-runtime.git", normalized_stdout)
                with self.assertRaisesRegex(ReviewError, "GitHub repository|scoped"):
                    issue_context(root, [89])
                self.assertFalse(gh_calls)
