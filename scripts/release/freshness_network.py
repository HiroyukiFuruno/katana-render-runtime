from __future__ import annotations

import json
import os
import re
from http.client import HTTPMessage
from typing import IO
from urllib import error, parse, request
from collections.abc import Callable

from freshness_policy import (
    TIMEOUT_SECONDS,
    MAX_RESPONSE_BYTES,
)
from freshness_model import (
    Version,
    Package,
)
from freshness_matching import (
    cargo_requirement_matches,
)


class _StripAuthorizationRedirectHandler(request.HTTPRedirectHandler):
    """転送先への認証情報流出を防ぐため、redirectでは認証ヘッダーを除去する。"""

    def redirect_request(
        self,
        req: request.Request,
        fp: IO[bytes],
        code: int,
        msg: str,
        headers: HTTPMessage,
        newurl: str,
    ) -> request.Request | None:
        redirected = super().redirect_request(req, fp, code, msg, headers, newurl)
        if redirected is not None:
            redirected.remove_header("Authorization")
        return redirected


def fetch(url: str) -> bytes:
    headers = {"Accept": "application/json", "User-Agent": "katana-render-runtime-release-freshness"}
    parsed_url = parse.urlsplit(url)
    if (
        parsed_url.scheme == "https"
        and parsed_url.hostname == "api.github.com"
        and parsed_url.port in (None, 443)
    ):
        token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
        if token:
            # ヘッダー例外へ秘密値が混入しないよう、可視 ASCII 以外を送信前に拒否する。
            if any(not 0x21 <= ord(character) <= 0x7E for character in token):
                raise ValueError("GitHub API token contains invalid header characters")
            headers["Authorization"] = f"Bearer {token}"
    try:
        opener = request.build_opener(_StripAuthorizationRedirectHandler())
        with opener.open(request.Request(url, headers=headers), timeout=TIMEOUT_SECONDS) as response:
            if not 200 <= response.status < 300:
                raise ValueError(f"HTTP {response.status}")
            body = response.read(MAX_RESPONSE_BYTES + 1)
    except (OSError, error.URLError, error.HTTPError) as exc:
        raise ValueError(f"request failed for {url}: {exc}") from exc
    if not isinstance(body, bytes):
        raise ValueError(f"response body is not bytes: {url}")
    if len(body) > MAX_RESPONSE_BYTES:
        raise ValueError(f"response exceeds {MAX_RESPONSE_BYTES} bytes: {url}")
    return body


def _cargo_latest(payload: object, package_name: str) -> str:
    if not isinstance(payload, dict) or not isinstance(payload.get("crate"), dict):
        raise ValueError(f"latest version response must be a JSON object: {package_name}")
    crate = payload["crate"]
    field = "max_stable_version" if "max_stable_version" in crate else "newest_version"
    value = crate.get(field)
    if not isinstance(value, str):
        raise ValueError(f"latest version missing for Rust dependency {package_name}")
    parsed = Version.parse(value)
    if field == "max_stable_version" and not parsed.stable:
        raise ValueError(f"max_stable_version is not stable for Rust dependency {package_name}")
    return value


def latest(package: Package, fetch: Callable[[str], bytes] = fetch) -> str:
    if package.ecosystem in {"Rust", "Rust manifest dependency"}:
        payload = json.loads(fetch(f"https://crates.io/api/v1/crates/{parse.quote(package.name, safe='')}").decode("utf-8"))
        return _cargo_latest(payload, package.name)
    elif package.ecosystem == "JavaScript":
        payload = json.loads(fetch(f"https://registry.npmjs.org/{parse.quote(package.name, safe='@')}/latest").decode("utf-8"))
        if not isinstance(payload, dict):
            raise ValueError(f"latest version response must be a JSON object: {package.name}")
        value = payload.get("version")
    else:
        kind, url = package.name.split("|", maxsplit=1)
        body = fetch(url).decode("utf-8")
        if kind == "drawio":
            payload = json.loads(body)
            if not isinstance(payload, dict):
                raise ValueError(f"latest version response must be a JSON object: {package.name}")
            value = payload.get("tag_name", "").removeprefix("v")
        elif kind == "plantuml":
            versions = re.findall(r"<version>([^<]+)</version>", body)
            value = max(versions, key=Version.parse, default="")
        else:
            payload = json.loads(body)
            if not isinstance(payload, dict):
                raise ValueError(f"latest version response must be a JSON object: {package.name}")
            value = payload.get("version")
    if not isinstance(value, str):
        raise ValueError(f"latest version missing for {package.ecosystem} dependency {package.name}")
    Version.parse(value)
    return value


def display_name(package: Package) -> str:
    return package.name.split("|", maxsplit=1)[0]


def is_stale(package: Package, resolved_version: str) -> bool:
    # Issue #109: R7924 0.157 RSS +0.125 MiB; R7940 0.156 +0.015625 MiB.
    # 各25回の同一入力診断に基づく候補保留であり、全84条件の受入を意味しない。
    if package.skia_hold_candidate and resolved_version == "0.157.0":
        return False
    # 0.5.4と0.5.5は同じ160件の長さ診断で現行のASTゲートに失敗した。
    if package.ast_lint_hold_candidate and resolved_version in {"0.5.4", "0.5.5"}:
        return False
    # Mermaid 12.4.1に#6823のUnicode Sankey lexer修正が含まれないため、検証済みのpatch版を保持する。
    if package.mermaid_sankey_hold_candidate and resolved_version == "12.4.1":
        return False
    current = Version.parse(package.current)
    resolved = Version.parse(resolved_version)
    if package.cargo_requirement is not None:
        return not cargo_requirement_matches(package.cargo_requirement, resolved)
    if package.incompatible_prefix_length is not None:
        length = package.incompatible_prefix_length
        return resolved.parts[:length] > current.parts[:length]
    return resolved > current
