"""分離済みの配布物を、実際に資産を所有するクレートごとに検証する。"""
from __future__ import annotations

import hashlib
import re
from collections.abc import Callable, Collection
from pathlib import Path
from tarfile import TarFile

from module_asset_provenance import OWNED

RUNTIME = Path("crates/katana-render-runtime")
GENERATED = "src/markdown/diagram_runtime/generated"
BUNDLES = {
    "katana-render-mermaid": ("mermaid", "zenuml"),
    "katana-render-drawio": ("drawio",),
    "katana-render-mathjax": ("mathjax",),
}
RESOURCES = {
    "katana-render-mermaid": "src/markdown/generated/zenuml-runtime-assets.bin.br",
    "katana-render-drawio": "src/markdown/drawio_renderer/generated/drawio-resources.bin.br",
    "katana-render-html": "src/renderer/backends/html_runtime/dom_bootstrap.js",
}
MERMAID_JS = "/".join(("vendor", "mermaid", *OWNED["mermaid"][1:]))
RAW_IMAGES = "src/markdown/drawio_renderer/js_runtime/resources/img/"
PROBES = (
    "assets/test-fixtures/font-probes/recursive-latin-crsv-normal.ttf",
    "assets/test-fixtures/font-probes/native-class-ja-probe.svg",
    "assets/test-fixtures/font-probes/licenses/Recursive-OFL-1.1.txt",
)
Read = Callable[[str], bytes]


def verify_runtime(files: Collection[str]) -> None:
    missing = set(PROBES).difference(files)
    if missing:
        raise ValueError(f"missing KRR probe fixtures: {sorted(missing)}")
    for path in files:
        if (path.startswith((RAW_IMAGES, GENERATED + "/")) or path in RESOURCES.values()
                or path.endswith(("/plantuml.jar", "/mermaid.min.js", "/mermaid.min.js.br"))):
            raise ValueError(f"duplicate or uncompressed resource in KRR: {path}")


def verify_bundles(names: tuple[str, ...], read: Read) -> None:
    expected = set()
    for name in names:
        file = f"{name}-runtime.min.js"
        data = read(f"{GENERATED}/{file}")
        if not data:
            raise ValueError(f"empty bundle: {file}")
        expected.add(f"{hashlib.sha256(data).hexdigest()}  {file}")
    rows = read(f"{GENERATED}/runtime-bundles.sha256").decode("ascii").splitlines()
    if len(rows) != len(expected) or set(rows) != expected:
        raise ValueError(f"bundle checksums differ: {names}")


def verify_plantuml(root: Path, files: Collection[str], read: Read) -> None:
    manifests = [p for p in files if re.fullmatch(r"vendor/plantuml/[0-9.]+/plantuml\.jar\.sha256", p)]
    if len(manifests) != 1 or any(p.endswith(".jar") for p in files):
        raise ValueError("PlantUML requires one checksum manifest and no JAR")
    from freshness_js import runtime_assets
    current, = (asset.current for asset in runtime_assets(root) if asset.name.startswith("plantuml|"))
    path = manifests[0]
    if path != f"vendor/plantuml/{current}/plantuml.jar.sha256":
        raise ValueError("PlantUML version differs from the runtime catalog")
    expected = (root / RUNTIME / path).read_bytes()
    if not re.fullmatch(rb"[a-f0-9]{64}  plantuml\.jar\n?", expected) or read(path) != expected:
        raise ValueError("PlantUML checksum differs")


def verify_resource(root: Path, name: str, read: Read) -> None:
    expected = (root / RUNTIME / name).read_bytes()
    if not expected or read(name) != expected:
        raise ValueError(f"owned resource differs from KRR: {name}")


def verify_owner(root: Path, owner: str, files: Collection[str], read: Read) -> None:
    if any(p.startswith(RAW_IMAGES) for p in files):
        raise ValueError(f"raw images in {owner}")
    if owner in BUNDLES:
        verify_bundles(BUNDLES[owner], read)
    if owner in RESOURCES:
        verify_resource(root, RESOURCES[owner], read)
    if owner == "katana-render-mermaid":
        verify_resource(root, MERMAID_JS + ".br", read)
    if owner == "katana-render-plantuml":
        verify_plantuml(root, files, read)


def verify_archive(root: Path, owner: str, version: str, tar: TarFile) -> None:
    prefix = f"{owner}-{version}/"
    files = {}
    for member in tar.getmembers():
        if member.isdir():
            continue
        name = member.name.removeprefix(prefix)
        if (not member.name.startswith(prefix) or not member.isfile() or name in files
                or ".." in name.split("/") or name.startswith("/")):
            raise ValueError(f"unexpected archive entry in {owner}: {name}")
        files[name] = member

    def read(name: str) -> bytes:
        member = files.get(name)
        stream = tar.extractfile(member) if member is not None else None
        if stream is None:
            raise ValueError(f"missing {owner} resource: {name}")
        with stream:
            return stream.read()

    verify_owner(root, owner, files.keys(), read)
