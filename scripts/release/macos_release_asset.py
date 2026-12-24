from urllib import parse, request

from macos_model import EvidenceError


def download_archive(url: str) -> bytes:
    limit = 32 * 1024 * 1024
    hosts = {"github.com", "release-assets.githubusercontent.com", "objects.githubusercontent.com"}
    try:
        req = request.Request(url, headers={
            "Accept": "application/octet-stream", "User-Agent": "katana-render-runtime-local-macos-evidence",
        })
        with request.urlopen(req, timeout=60) as response:
            target = parse.urlparse(response.geturl())
            if target.scheme != "https" or target.hostname not in hosts:
                raise EvidenceError("official asset redirected to an untrusted host")
            archive: bytes = response.read(limit + 1)
    except OSError as exc:
        raise EvidenceError("official asset download failed") from exc
    if len(archive) > limit:
        raise EvidenceError("official archive exceeds the size limit")
    return archive
