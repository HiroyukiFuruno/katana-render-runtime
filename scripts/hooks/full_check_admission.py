#!/usr/bin/env python3
"""Bind the lightweight harness preflight to the source admitted to the Moon full check."""

from __future__ import annotations

import argparse
from collections.abc import Iterable, Mapping
import hashlib
import json
import os
import re
from datetime import datetime
from pathlib import Path
import subprocess
import sys
from local_review_state import ReviewError, command, strict_json


SCHEMA_VERSION = 1
RECEIPT_RELATIVE = Path("tmp/full-check-admission/receipt.json")
PREFLIGHT_COMMAND = ("bun", "scripts/html/harness-contract-cli.ts")
SOURCE_STATIC_COMMAND = (
    "bun", "run", "moon", "--concurrency", "3", "exec", "krr:source-static",
    "--on-failure", "continue", "--no-actions",
)
TRUSTED_BOT = "chatgpt-codex-connector[bot]"
TRUSTED_BOT_ID = 199175422
TRUSTED_BOT_NODE_ID = "BOT_kgDOC98s_g"


def git_head(root: Path) -> str:
    return command(["git", "rev-parse", "HEAD"], root).strip()


def worktree_clean(root: Path) -> bool:
    return not command(["git", "status", "--porcelain=v1", "--untracked-files=normal"], root)


def input_digest(root: Path) -> str:
    tracked = command(["git", "ls-files", "-z"], root).split("\0")
    digest = hashlib.sha256()
    for relative in sorted(path for path in tracked if path and not path.startswith("tmp/")):
        path = root / relative
        digest.update(relative.encode("utf-8"))
        digest.update(b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")
    return digest.hexdigest()


def receipt_path(root: Path) -> Path:
    return root / RECEIPT_RELATIVE


def preflight_snapshot(root: Path) -> Mapping[str, object]:
    return {
        "actual_head_sha": git_head(root),
        "input_digest": input_digest(root),
        "worktree_clean": worktree_clean(root),
    }


def record_preflight(
    root: Path,
    *,
    before: Mapping[str, object],
    after: Mapping[str, object],
    stdout: str,
    returncode: int,
    requires_clean: bool,
) -> Mapping[str, object]:
    """Persist the one preflight process already run by the full-check runner.

    This intentionally does not execute a second harness command.  The receipt is
    only useful when that exact process succeeded and its input remains current.
    """
    if set(before) != {"actual_head_sha", "input_digest", "worktree_clean"}:
        raise ReviewError("限定事前検査の開始snapshotが不正です")
    if set(after) != {"actual_head_sha", "input_digest", "worktree_clean"}:
        raise ReviewError("限定事前検査の終了snapshotが不正です")
    if before != after:
        raise ReviewError("限定事前検査の入力、HEADまたは作業treeが実行中に変化しました")
    payload: dict[str, object] = {
        "schema_version": SCHEMA_VERSION,
        "actual_head_sha": before["actual_head_sha"],
        "worktree_clean": before["worktree_clean"],
        "requires_clean": requires_clean,
        "input_digest_before": before["input_digest"],
        "input_digest_after": after["input_digest"],
        "pipeline": {
            "command": list(PREFLIGHT_COMMAND),
            "exit_code": returncode,
            "stdout_sha256": hashlib.sha256(stdout.encode("utf-8")).hexdigest(),
        },
    }
    target = receipt_path(root)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(payload, sort_keys=True) + "\n", encoding="utf-8")
    return payload


def verify_receipt(
    root: Path, current: Mapping[str, object] | None = None
) -> Mapping[str, object]:
    current = preflight_snapshot(root) if current is None else current
    flags: dict[str, object] = {
        "receipt_present": receipt_path(root).is_file(),
        "actual_head_sha": current["actual_head_sha"],
        "worktree_clean": current["worktree_clean"],
    }
    if flags["receipt_present"] is not True:
        return flags
    try:
        value = strict_json(receipt_path(root).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, ReviewError):
        flags["receipt_valid"] = False
        return flags
    if not isinstance(value, dict) or value.get("schema_version") != SCHEMA_VERSION:
        flags["receipt_valid"] = False
        return flags
    flags["receipt_valid"] = True
    flags["input_digest_matches"] = (
        value.get("input_digest_before") == current["input_digest"]
        and value.get("input_digest_after") == current["input_digest"]
    )
    pipeline = value.get("pipeline")
    flags["pipeline_passed"] = (
        isinstance(pipeline, dict)
        and pipeline.get("command") == list(PREFLIGHT_COMMAND)
        and type(pipeline.get("exit_code")) is int
        and pipeline.get("exit_code") == 0
    )
    flags["receipt_head_matches_checkout"] = value.get("actual_head_sha") == flags["actual_head_sha"]
    flags["worktree_state_matches"] = value.get("worktree_clean") == flags["worktree_clean"]
    flags["requires_clean"] = value.get("requires_clean")
    flags["clean_requirement_satisfied"] = (
        flags["requires_clean"] is False
        or (flags["requires_clean"] is True and flags["worktree_clean"] is True)
    )
    return flags


def receipt_accepted(flags: Mapping[str, object]) -> bool:
    return all(
        flags.get(name) is True
        for name in (
            "receipt_present",
            "receipt_valid",
            "input_digest_matches",
            "pipeline_passed",
            "receipt_head_matches_checkout",
            "worktree_state_matches",
            "clean_requirement_satisfied",
        )
    )


def run_preflight(
    root: Path, *, requires_clean: bool = False
) -> subprocess.CompletedProcess[str]:
    """Run the sole lightweight harness process and bind its result to this source."""
    before = preflight_snapshot(root)
    result = subprocess.run(
        PREFLIGHT_COMMAND,
        check=False,
        shell=False,
        cwd=root,
        capture_output=True,
        text=True,
    )
    if result.stdout:
        sys.stdout.write(result.stdout)
        sys.stdout.flush()
    if result.stderr:
        sys.stderr.write(result.stderr)
        sys.stderr.flush()
    after = preflight_snapshot(root)
    try:
        record_preflight(
            root,
            before=before,
            after=after,
            stdout=result.stdout,
            returncode=result.returncode,
            requires_clean=requires_clean,
        )
    except ReviewError as error:
        if result.returncode != 0:
            print(
                "限定事前検査の証跡を拒否しましたが、元の終了コードを維持します: "
                f"exit={result.returncode}; {error}",
                file=sys.stderr,
            )
            return result
        raise
    if result.returncode != 0:
        return result
    if not receipt_accepted(verify_receipt(root, after)):
        raise ReviewError("限定事前検査の証跡を現在の入力へ束縛できません")
    return result


def _receipt_payload(root: Path) -> dict[str, object]:
    try:
        payload = strict_json(receipt_path(root).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, ReviewError) as error:
        raise ReviewError("限定事前検査の証跡を読み込めません") from error
    if not isinstance(payload, dict) or payload.get("schema_version") != SCHEMA_VERSION:
        raise ReviewError("限定事前検査の証跡schemaが不正です")
    return payload


def record_source_static(
    root: Path,
    *,
    before: Mapping[str, object],
    after: Mapping[str, object],
    returncode: int,
) -> Mapping[str, object]:
    if set(before) != {"actual_head_sha", "input_digest", "worktree_clean"}:
        raise ReviewError("限定静的検査の開始snapshotが不正です")
    if set(after) != {"actual_head_sha", "input_digest", "worktree_clean"}:
        raise ReviewError("限定静的検査の終了snapshotが不正です")
    if before != after:
        raise ReviewError("限定静的検査の入力、HEADまたは作業treeが実行中に変化しました")
    payload = _receipt_payload(root)
    payload["source_static"] = {
        "command": list(SOURCE_STATIC_COMMAND),
        "exit_code": returncode,
        "source_before": dict(before),
        "source_after": dict(after),
    }
    receipt_path(root).write_text(json.dumps(payload, sort_keys=True) + "\n", encoding="utf-8")
    return payload


def verify_ci_receipt(
    root: Path, current: Mapping[str, object] | None = None
) -> Mapping[str, object]:
    current = preflight_snapshot(root) if current is None else current
    flags = dict(verify_receipt(root, current))
    flags["source_static_present"] = False
    if not receipt_accepted(flags):
        return flags
    try:
        payload = _receipt_payload(root)
    except ReviewError:
        flags["source_static_valid"] = False
        return flags
    source_static = payload.get("source_static")
    flags["source_static_present"] = isinstance(source_static, dict)
    if not isinstance(source_static, dict):
        return flags
    flags["source_static_passed"] = (
        source_static.get("command") == list(SOURCE_STATIC_COMMAND)
        and type(source_static.get("exit_code")) is int
        and source_static.get("exit_code") == 0
    )
    flags["source_static_source_matches"] = (
        source_static.get("source_before") == current
        and source_static.get("source_after") == current
    )
    return flags


def ci_preflight_accepted(flags: Mapping[str, object]) -> bool:
    return receipt_accepted(flags) and flags.get("requires_clean") is True


def ci_receipt_accepted(flags: Mapping[str, object]) -> bool:
    return ci_preflight_accepted(flags) and all(
        flags.get(name) is True
        for name in ("source_static_present", "source_static_passed", "source_static_source_matches")
    )


def run_source_static(root: Path) -> subprocess.CompletedProcess[bytes]:
    before = preflight_snapshot(root)
    if not ci_preflight_accepted(verify_receipt(root, before)):
        raise ReviewError("限定静的検査の前にharness証跡を現在の入力へ束縛できません")
    result = subprocess.run(SOURCE_STATIC_COMMAND, check=False, shell=False, cwd=root)
    after = preflight_snapshot(root)
    try:
        record_source_static(root, before=before, after=after, returncode=result.returncode)
    except ReviewError as error:
        if result.returncode != 0:
            print(
                "限定静的検査の証跡を拒否しましたが、元の終了コードを維持します: "
                f"exit={result.returncode}; {error}",
                file=sys.stderr,
            )
            return result
        raise
    if result.returncode == 0 and not ci_receipt_accepted(verify_ci_receipt(root, after)):
        raise ReviewError("限定静的検査の証跡を現在の入力へ束縛できません")
    return result


def review_receipt_state(body: str) -> Mapping[str, object] | None:
    marker = "<!-- codex-review-state:v1 "
    start = body.find(marker)
    end = body.find(" -->", start)
    if start < 0 or end < 0:
        return None
    try:
        state = strict_json(body[start + len(marker):end]).get("code_review")
    except (AttributeError, ReviewError):
        return None
    return state if isinstance(state, dict) else None


def review_receipt_matches(body: str, head: str) -> bool:
    state = review_receipt_state(body)
    return bool(
        state
        and state.get("commit_sha") == head
        and state.get("status") == "completed"
        and state.get("has_unresolved_findings") is False
    )


def _flatten_pages(value: object) -> list[object]:
    if not isinstance(value, list):
        raise ReviewError("GitHub review response is not paginated JSON")
    return [entry for page in value for entry in (page if isinstance(page, list) else [page])]


def _gh_json(arguments: list[str]) -> object:
    result = subprocess.run(arguments, check=True, cwd=Path.cwd(), capture_output=True, text=True)
    return strict_json(result.stdout)


def _unresolved_thread_count(pages: Iterable[object]) -> int:
    unresolved = 0
    for page in pages:
        if not isinstance(page, Mapping):
            raise ReviewError("GitHub review thread response is incomplete") from None
        data = page.get("data")
        repository = data.get("repository") if isinstance(data, Mapping) else None
        pull_request = repository.get("pullRequest") if isinstance(repository, Mapping) else None
        review_threads = pull_request.get("reviewThreads") if isinstance(pull_request, Mapping) else None
        nodes = review_threads.get("nodes") if isinstance(review_threads, Mapping) else None
        if not isinstance(nodes, list):
            raise ReviewError("GitHub review thread nodes are invalid")
        for node in nodes:
            if not isinstance(node, dict) or type(node.get("isResolved")) is not bool:
                raise ReviewError("GitHub review thread state is invalid")
            unresolved += not node["isResolved"]
    return unresolved



def _complete_thread_pages(pages: list[object]) -> bool:
    if not pages:
        return False
    seen: set[str] = set()
    for index, page in enumerate(pages):
        if not isinstance(page, Mapping):
            return False
        data = page.get("data")
        repo = data.get("repository") if isinstance(data, Mapping) else None
        pull = repo.get("pullRequest") if isinstance(repo, Mapping) else None
        threads = pull.get("reviewThreads") if isinstance(pull, Mapping) else None
        info = threads.get("pageInfo") if isinstance(threads, Mapping) else None
        if not isinstance(info, Mapping) or type(info.get("hasNextPage")) is not bool:
            return False
        if info["hasNextPage"] != (index < len(pages) - 1):
            return False
        cursor = info.get("endCursor")
        if info["hasNextPage"]:
            if not isinstance(cursor, str) or not cursor or cursor in seen:
                return False
            seen.add(cursor)
    return True


def _trusted_formal_review_for_head(
    reviews: list[object], comments: list[object], pull: Mapping[str, object], head: str,
) -> bool:
    final_time = _latest_final_marker_time(comments, pull, head)
    if final_time is None:
        return False
    for review in reviews:
        if not isinstance(review, dict) or not isinstance(review.get("user"), dict):
            continue
        author = review["user"]
        if (
            author.get("login") != TRUSTED_BOT or author.get("type") != "Bot"
            or author.get("id") != TRUSTED_BOT_ID or author.get("node_id") != TRUSTED_BOT_NODE_ID
            or review.get("commit_id") != head or review.get("state") != "COMMENTED"
        ):
            continue
        text = review.get("body")
        submitted = review.get("submitted_at")
        if not isinstance(text, str) or not isinstance(submitted, str):
            continue
        matches = re.findall(r"(?m)^\*\*Reviewed commit:\*\* `([0-9a-f]{7,40})`\s*$", text)
        if len(matches) != 1 or not head.startswith(matches[0]) or "<!-- codex-review-receipt:v1 -->" not in text:
            continue
        try:
            if datetime.fromisoformat(submitted.replace("Z", "+00:00")) > final_time:
                return True
        except (ValueError, TypeError):
            continue
    return False


def _latest_final_marker_time(
    comments: list[object], pull: Mapping[str, object], head: str,
) -> datetime | None:
    author = pull.get("user")
    body = pull.get("body")
    if not isinstance(author, dict) or not isinstance(author.get("login"), str) or not isinstance(body, str):
        return None
    digest = hashlib.sha256(body.encode("utf-8")).hexdigest()
    marker = f"<!-- krr-review phase=final head={head} body-sha256={digest} -->"
    markers: list[tuple[datetime, str]] = []
    for item in comments:
        if not isinstance(item, dict) or not isinstance(item.get("user"), dict):
            continue
        user = item["user"]
        text = item.get("body")
        if (
            user.get("login") != author["login"]
            or user.get("type") != "User"
            or not isinstance(text, str)
            or "<!-- krr-review phase=final " not in text
        ):
            continue
        try:
            created = datetime.fromisoformat(str(item.get("created_at")).replace("Z", "+00:00"))
        except (ValueError, TypeError):
            continue
        markers.append((created, text))
    if not markers:
        return None
    final_time, latest_marker = max(markers, key=lambda pair: pair[0])
    return final_time if marker in latest_marker else None


def _trusted_issue_receipt_for_head(
    comments: list[object], pull: Mapping[str, object], head: str,
) -> bool:
    marker_time = _latest_final_marker_time(comments, pull, head)
    if marker_time is None:
        return False
    receipt_header = re.compile(
        r"\A<!-- codex-review-receipt:v1 -->\n\n"
        r"Codex Review: Didn't find any major issues\.(?: [^<>\r\n]{1,160})?\n\n"
        r"\*\*Reviewed commit:\*\* `([0-9a-f]{10,40})`(?:\n|\Z)"
    )
    for item in comments:
        if not isinstance(item, dict) or not isinstance(item.get("user"), dict):
            continue
        user = item["user"]
        text = item.get("body")
        created = item.get("created_at")
        updated = item.get("updated_at")
        if (
            user.get("login") != TRUSTED_BOT
            or user.get("type") != "Bot"
            or user.get("id") != TRUSTED_BOT_ID
            or user.get("node_id") != TRUSTED_BOT_NODE_ID
            or not isinstance(text, str)
            or not isinstance(created, str)
            or not isinstance(updated, str)
        ):
            continue
        reviewed = receipt_header.match(text)
        if (reviewed is None or text.count("**Reviewed commit:**") != 1
                or text.count("<!-- codex-review-receipt:v1 -->") != 1
                or not head.startswith(reviewed.group(1))):
            continue
        try:
            created_time = datetime.fromisoformat(created.replace("Z", "+00:00"))
            updated_time = datetime.fromisoformat(updated.replace("Z", "+00:00"))
            if not marker_time < created_time <= updated_time:
                continue
        except (ValueError, TypeError):
            continue
        return True
    return False


def formal_changes_requested(reviews: Iterable[object]) -> int:
    """Count each reviewer's unresolved change request across the whole PR history."""
    latest: dict[str, tuple[tuple[str, str], str]] = {}
    for review in reviews:
        if not isinstance(review, dict):
            raise ReviewError("formal review response is invalid")
        user = review.get("user")
        state = review.get("state")
        if not isinstance(user, dict) or not isinstance(user.get("login"), str) or not isinstance(state, str):
            raise ReviewError("formal review response is invalid")
        # A pending review is not submitted, and a comment-only review does not
        # dismiss a prior change request.  Only a subsequent approval or an
        # explicit dismissal clears the reviewer's blocking state.
        if state not in {"APPROVED", "CHANGES_REQUESTED", "DISMISSED"}:
            continue
        login = user["login"]
        order = (str(review.get("submitted_at", "")), str(review.get("id", "")))
        if login not in latest or latest[login][0] < order:
            latest[login] = (order, state)
    return sum(state == "CHANGES_REQUESTED" for _order, state in latest.values())


def verify_ready_pr_review(root: Path, event_path: Path, repository: str) -> Mapping[str, object]:
    """Use immutable PR event identity; this is intentionally not used for Draft checks."""
    try:
        event = strict_json(event_path.read_text(encoding="utf-8"))
        pull = event["pull_request"]
        number = event["number"]
        head = pull["head"]["sha"]
    except (OSError, KeyError, TypeError, ReviewError) as error:
        raise ReviewError("pull request event identity is unavailable") from error
    if type(number) is not int or not isinstance(head, str) or not head or pull.get("draft") is not False:
        raise ReviewError("ready pull request identity is invalid")
    # pull_request jobs normally use GitHub's synthetic merge checkout.  Review
    # identity is therefore bound to the immutable event head, not GITHUB_SHA.
    owner, name = repository.split("/", 1)
    comments = _flatten_pages(_gh_json([
        "gh", "api", "--paginate", "--slurp", f"repos/{repository}/issues/{number}/comments?per_page=100",
    ]))
    formal_reviews = _flatten_pages(_gh_json([
        "gh", "api", "--paginate", "--slurp", f"repos/{repository}/pulls/{number}/reviews?per_page=100",
    ]))
    query = (
        "query($owner:String!,$repo:String!,$number:Int!,$endCursor:String){repository(owner:$owner,name:$repo){"
        "pullRequest(number:$number){reviewThreads(first:100,after:$endCursor){nodes{isResolved}pageInfo{hasNextPage,endCursor}}}}}"
    )
    threads = _flatten_pages(_gh_json([
        "gh", "api", "graphql", "--paginate", "--slurp", "-f", f"query={query}",
        "-F", f"owner={owner}", "-F", f"repo={name}", "-F", f"number={number}", "-F", "endCursor=null",
    ]))
    matching = [
        item for item in comments
        if isinstance(item, dict)
        and isinstance(item.get("user"), dict)
        and item["user"].get("login") == TRUSTED_BOT
        and item["user"].get("type") == "Bot"
        and isinstance(item.get("body"), str)
        and (review_receipt_state(item["body"]) or {}).get("commit_sha") == head
    ]
    latest = max(
        matching,
        key=lambda item: (str(item.get("updated_at", "")), str(item.get("id", ""))),
        default=None,
    )
    review_complete = bool(latest and review_receipt_matches(str(latest["body"]), head))
    if not _complete_thread_pages(threads):
        raise ReviewError("GitHub review thread pagination is incomplete")
    unresolved = _unresolved_thread_count(threads)
    changes_requested = formal_changes_requested(formal_reviews)
    if not review_complete and unresolved == 0 and changes_requested == 0:
        review_complete = (
            _trusted_formal_review_for_head(formal_reviews, comments, pull, head)
            or _trusted_issue_receipt_for_head(comments, pull, head)
        )
    return {
        "review_complete": review_complete,
        "unresolved_threads": unresolved,
        "formal_changes_requested": changes_requested,
        "review_head_sha": head,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify-ready-pr-review", action="store_true")
    parser.add_argument("--run-preflight", action="store_true")
    parser.add_argument("--run-source-static", action="store_true")
    parser.add_argument("--verify-ci-admission", action="store_true")
    args = parser.parse_args(argv)
    root = Path.cwd().resolve()
    try:
        if args.run_preflight:
            return run_preflight(root, requires_clean=True).returncode
        if args.run_source_static:
            return run_source_static(root).returncode
        if args.verify_ci_admission:
            flags = verify_ci_receipt(root)
            print(json.dumps(flags, sort_keys=True))
            return 0 if ci_receipt_accepted(flags) else 1
        if args.verify_ready_pr_review:
            if os.environ.get("GITHUB_EVENT_NAME") != "pull_request":
                return 0
            event_path = os.environ.get("GITHUB_EVENT_PATH")
            repository = os.environ.get("GITHUB_REPOSITORY")
            if not event_path or not repository:
                raise ReviewError("ready PR review context is unavailable")
            flags = verify_ready_pr_review(root, Path(event_path), repository)
            print(json.dumps(flags, sort_keys=True))
            return 0 if (
                flags["review_complete"] is True
                and flags["unresolved_threads"] == 0
                and flags["formal_changes_requested"] == 0
            ) else 1
        flags = verify_receipt(root)
        print(json.dumps(flags, sort_keys=True))
        return 0 if receipt_accepted(flags) else 1
    except (OSError, subprocess.SubprocessError, ReviewError, ValueError) as error:
        print(f"full-check admission rejected: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
