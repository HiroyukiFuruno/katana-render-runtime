from __future__ import annotations

import json
import tempfile
import unittest
import local_review_state
from pathlib import Path
from unittest.mock import patch
from typing import Any
from local_review_state import ReviewError, command, issue_context


class IssueIdentityTest(unittest.TestCase):
    def test_same_issue_body_does_not_expire_on_comment_timestamp(self) -> None:
        payload = {"number": 89, "title": "quality", "body": "requirements", "state": "open",
                   "html_url": "https://github.com/HiroyukiFuruno/katana-render-runtime/issues/89",
                   "updated_at": "before"}
        remote_url = "git@github.com:HiroyukiFuruno/katana-render-runtime.git"

        def fake_command(
            arguments: list[str], root: Path, input_bytes: bytes | None = None
        ) -> str:
            if arguments[:3] == ["git", "remote", "get-url"]:
                return remote_url
            if arguments[0] == "gh":
                return json.dumps(payload)
            return command(arguments, root, input_bytes)

        with patch("local_review_state.command", side_effect=fake_command):
            before = issue_context(Path.cwd(), [89])
        payload["updated_at"] = "after comment"
        with patch("local_review_state.command", side_effect=fake_command):
            self.assertEqual(before, issue_context(Path.cwd(), [89]))

    def test_github_origin_url_forms_share_the_same_issue_context(self) -> None:
        payload = {"number": 89, "title": "quality", "body": "requirements", "state": "open",
                   "html_url": "https://github.com/HiroyukiFuruno/katana-render-runtime/issues/89"}
        origins = (
            "http://github.com/HiroyukiFuruno/katana-render-runtime.git/",
            "https://github.com/HiroyukiFuruno/katana-render-runtime.git",
            "https://github.com/HiroyukiFuruno/katana-render-runtime.git/",
            "https://github.com:443/HiroyukiFuruno/katana-render-runtime.git",
            "https://github.com/%48iroyukiFuruno/katana-render-runtime.git",
            "https://%67ithub.com/HiroyukiFuruno/katana-render-runtime.git",
            "https://%47itHub.com/HiroyukiFuruno/katana-render-runtime.git",
            "https://github.com/HiroyukiFuruno/%6batana-render-runtime.git",
            "git@github.com:HiroyukiFuruno/katana-render-runtime.git",
            "git@github.com:HiroyukiFuruno/katana-render-runtime.git/",
            "git@GitHub.com:HiroyukiFuruno/katana-render-runtime.git",
            "ssh://git@github.com/HiroyukiFuruno/katana-render-runtime.git",
            "ssh://git@github.com/HiroyukiFuruno/katana-render-runtime.git/",
            "ssh://git@github.com:22/HiroyukiFuruno/katana-render-runtime.git",
            "ssh://g%69t@github.com/HiroyukiFuruno/katana-render-runtime.git",
            "ssh://git@github%2ecom/HiroyukiFuruno/katana-render-runtime.git",
            "ssh://git@github.com:%32%32/HiroyukiFuruno/katana-render-runtime.git",
            "ssh://git@github.com/HiroyukiFuruno%2fkatana-render-runtime.git",
            "ssh://git@github.com/HiroyukiFuruno/katana-render-runtime%2egit",
        )
        observed = []
        for origin in origins:
            with self.subTest(origin=origin), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                command(["git", "init", "--quiet"], root)
                command(["git", "remote", "add", "origin", origin], root)
                gh_calls: list[list[str]] = []

                def real_git_mock_gh(
                    arguments: list[str], cwd: Path, input_bytes: bytes | None = None,
                    calls: list[list[str]] = gh_calls, response: dict[str, Any] = payload,
                ) -> str:
                    if arguments[0] == "gh":
                        calls.append(arguments)
                        return json.dumps(response)
                    return command(arguments, cwd, input_bytes)

                with patch("local_review_state.command", side_effect=real_git_mock_gh):
                    observed.append(issue_context(root, [89]))
                self.assertEqual(len(gh_calls), 1)
                self.assertEqual(gh_calls[0], ["gh", "api", "--hostname", "github.com", "repos/HiroyukiFuruno/katana-render-runtime/issues/89"])
        self.assertTrue(all(value == observed[0] for value in observed[1:]))

    def test_repository_url_trims_only_one_terminal_slash(self) -> None:
        valid_origins = (
            "http://github.com/HiroyukiFuruno/katana-render-runtime.git/",
            "https://github.com/HiroyukiFuruno/katana-render-runtime.git/",
            "ssh://git@github.com/HiroyukiFuruno/katana-render-runtime.git/",
            "git@github.com:HiroyukiFuruno/katana-render-runtime.git/",
        )
        for origin in valid_origins:
            with self.subTest(origin=origin):
                self.assertEqual(
                    local_review_state._github_repository(origin),
                    "HiroyukiFuruno/katana-render-runtime",
                )

        invalid_origins = (
            "http://github.com/HiroyukiFuruno/katana-render-runtime.git//",
            "https://github.com/HiroyukiFuruno/katana-render-runtime.git//",
            "ssh://git@github.com/HiroyukiFuruno/katana-render-runtime.git//",
            "git@github.com:HiroyukiFuruno/katana-render-runtime.git//",
            "http://github.com/HiroyukiFuruno/nested/katana-render-runtime.git/",
            "http://example.com/HiroyukiFuruno/katana-render-runtime.git/",
        )
        for origin in invalid_origins:
            with self.subTest(origin=origin), self.assertRaisesRegex(ReviewError, "GitHub repository"):
                local_review_state._github_repository(origin)
