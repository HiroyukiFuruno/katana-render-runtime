from __future__ import annotations

import json
import re
from typing import Any
from urllib import error, parse, request

from macos_tool_model import MAX_ARCHIVE_BYTES, MAX_METADATA_BYTES, ProvenanceError

FORMULA_API = "https://formulae.brew.sh/api/formula/"


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ProvenanceError("official metadata contains duplicate keys")
        result[key] = value
    return result


def _read_url(url: str, limit: int, headers: dict[str, str] | None = None) -> bytes:
    allowed = {"formulae.brew.sh", "api.github.com", "github.com", "release-assets.githubusercontent.com", "ghcr.io", "pkg-containers.githubusercontent.com"}
    initial = parse.urlparse(url)
    if initial.scheme != "https" or initial.hostname not in allowed or initial.username or initial.password:
        raise ProvenanceError("official artifact URL is unsupported")
    try:
        req = request.Request(url, headers={"User-Agent": "krr-local-tool-provenance", **(headers or {})})
        with request.urlopen(req, timeout=30) as response:
            final = parse.urlparse(response.geturl())
            if final.scheme != "https" or final.hostname not in allowed or final.username or final.password:
                raise ProvenanceError("official artifact redirected to an unsupported host")
            value = response.read(limit + 1)
    except (OSError, error.URLError) as exc:
        raise ProvenanceError("official artifact could not be retrieved") from exc
    if not isinstance(value, bytes) or not value or len(value) > limit:
        raise ProvenanceError("official artifact exceeds its bounded size")
    return value


def fetch_official_json(url: str) -> Any:
    try:
        return json.loads(_read_url(url, MAX_METADATA_BYTES), object_pairs_hook=_unique_object)
    except (ValueError, UnicodeError) as exc:
        raise ProvenanceError("official metadata is invalid JSON") from exc


def fetch_official_archive(url: str) -> bytes:
    headers: dict[str, str] = {}
    if url.startswith("https://ghcr.io/v2/homebrew/core/"):
        match = re.fullmatch(r"https://ghcr\.io/v2/homebrew/core/([a-z0-9+._-]+(?:/[0-9]+)?)/blobs/sha256:([0-9a-f]{64})", url)
        if match is None:
            raise ProvenanceError("Homebrew bottle URL is invalid")
        # WHY: 公開bottleもGHCRの匿名pull tokenが必要で、ローカルBrew認証には依存しない。
        token_url = "https://ghcr.io/token?" + parse.urlencode({
            "service": "ghcr.io", "scope": f"repository:homebrew/core/{match.group(1)}:pull",
        })
        token = fetch_official_json(token_url)
        if not isinstance(token, dict) or not isinstance(token.get("token"), str) or not token["token"]:
            raise ProvenanceError("public Homebrew bottle token is unavailable")
        headers["Authorization"] = "Bearer " + token["token"]
    return _read_url(url, MAX_ARCHIVE_BYTES, headers)
