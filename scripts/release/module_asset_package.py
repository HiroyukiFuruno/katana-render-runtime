"""KRRが公開する二つのクレートでDraw.io資産の配置を検査する。"""
from collections.abc import Collection
from pathlib import PurePosixPath

from module_asset_provenance import OWNED

DRAWIO = "vendor/drawio/" + OWNED["drawio"][1]
MANIFESTS = {f"{DRAWIO}/LICENSE", f"{DRAWIO}/drawio.min.js.sha256"}
PAYLOAD = {
    "assets/drawio.min.js.br",
    "assets/drawio-arista-resources.bin.br",
    "assets/licenses/drawio/LICENSE",
}


def verify_assets(runtime: Collection[str], assets: Collection[str]) -> None:
    missing = MANIFESTS.difference(runtime) | PAYLOAD.difference(assets)
    if missing:
        raise ValueError(f"missing runtime asset package files: {sorted(missing)}")
    for path in runtime:
        if PurePosixPath(path).name in {"drawio.min.js", "drawio.min.js.br", "drawio-arista-resources.bin.br"}:
            raise ValueError(f"duplicate Draw.io runtime asset: {path}")
    for path in assets:
        if PurePosixPath(path).name == "drawio.min.js":
            raise ValueError(f"uncompressed Draw.io asset: {path}")
