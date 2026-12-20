from __future__ import annotations

from pathlib import Path
from unittest.mock import patch
from local_review_state import ReviewError, issue_context
from local_review_cases_origin import OriginFixture


class OriginUrlsTest(OriginFixture):
    def test_invalid_scp_origins_are_rejected_before_github_api_call(self) -> None:
        invalid_origins = (
            "Git@github.com:HiroyukiFuruno/katana-render-runtime.git",
            "git@github.com:2222/HiroyukiFuruno/katana-render-runtime.git",
            "git@github.com/HiroyukiFuruno/katana-render-runtime.git",
            "git@github.com:HiroyukiFuruno/nested/katana-render-runtime.git",
            "git@github.com:HiroyukiFuruno/katana-render-runtime.git?query=1",
            "git@github.com:HiroyukiFuruno/katana-render-runtime.git#fragment",
            "git%40github.com:HiroyukiFuruno/katana-render-runtime.git",
            "git@github%2ecom:HiroyukiFuruno/katana-render-runtime.git",
            "git@github.com%3aHiroyukiFuruno/katana-render-runtime.git",
            "git@github.com:OtherOwner/katana-render-runtime.git@extra",
            "git@github.com:HiroyukiFuruno/katana-render-runtime.git%0a",
        )
        for origin in invalid_origins:
            with self.subTest(origin=origin), self.invalid_origin_git_fixture(origin) as (
                root, gh_calls
            ):
                with self.assertRaisesRegex(ReviewError, "GitHub repository|scoped"):
                    issue_context(root, [89])
                self.assertFalse(gh_calls)

    def test_invalid_https_origins_are_rejected_before_github_api_call(self) -> None:
        invalid_origins = (
            "https://github.com:444/HiroyukiFuruno/katana-render-runtime.git",
            "https://user@github.com/HiroyukiFuruno/katana-render-runtime.git",
            "https://git:secret@github.com/HiroyukiFuruno/katana-render-runtime.git",
            "https://github.com/HiroyukiFuruno/katana-render-runtime.git?query=1",
            "https://github.com/HiroyukiFuruno/katana-render-runtime.git?",
            "https://github.com/HiroyukiFuruno/katana-render-runtime.git#fragment",
            "https://github.com/HiroyukiFuruno/katana-render-runtime.git#",
            "https://github.com:/HiroyukiFuruno/katana-render-runtime.git",
            "https://github.com/HiroyukiFuruno/katana-render-runtime.git%G1",
            "https://github.com/HiroyukiFuruno/katana-render-runtime.git%FF",
            "https://github.com/HiroyukiFuruno/katana-render-runtime.git?%FF",
            "https://user%40github.com/HiroyukiFuruno/katana-render-runtime.git",
            "https://github.com/HiroyukiFuruno/katana-render-runtime.git%3Fquery=1",
            "https://github.com/HiroyukiFuruno/katana-render-runtime.git%23fragment",
            "https://github.com/HiroyukiFuruno%2fnested/katana-render-runtime.git",
            "https://github.com:444/HiroyukiFuruno/katana-render-runtime.git",
            "https://github.com:%34%34%34/HiroyukiFuruno/katana-render-runtime.git",
            "https://github.com%2fHiroyukiFuruno/katana-render-runtime.git",
            "https://github.com%3a443/HiroyukiFuruno/katana-render-runtime.git",
            "https://git%40github.com/HiroyukiFuruno/katana-render-runtime.git",
            "https://%2567ithub.com/HiroyukiFuruno/katana-render-runtime.git",
            "https://github.com/HiroyukiFuruno/katana-render-%2572untime.git",
            "https://github.com/HiroyukiFuruno/katana-render-runtime.git\r",
            "https://github.com/HiroyukiFuruno/\r\nkatana-render-runtime.git",
        )
        for origin in invalid_origins:
            with self.subTest(origin=repr(origin)), self.invalid_origin_git_fixture(origin) as (
                root, gh_calls
            ):
                with self.assertRaisesRegex(ReviewError, "GitHub repository|scoped"):
                    issue_context(root, [89])
                self.assertFalse(gh_calls)

    def test_invalid_surrogate_https_origin_is_rejected_before_github_api_call(self) -> None:
        gh_calls: list[list[str]] = []
        origin = "https://github.com/HiroyukiFuruno/katana-render-runtime\udcff.git"

        def mocked_command(
            arguments: list[str], _root: Path, input_bytes: bytes | None = None
        ) -> str:
            if arguments[:3] == ["git", "remote", "get-url"]:
                return origin
            if arguments[0] == "gh":
                gh_calls.append(arguments)
                return "{}"
            self.fail(f"unexpected command: {arguments}")

        with patch("local_review_state.command", side_effect=mocked_command):
            with self.assertRaisesRegex(ReviewError, "GitHub repository"):
                issue_context(Path.cwd(), [89])
        self.assertFalse(gh_calls)
