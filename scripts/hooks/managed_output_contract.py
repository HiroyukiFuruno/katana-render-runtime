"""検証出力の名前空間、保護参照、所有マーカーを管理する。"""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import shutil

ROOT = Path(__file__).resolve().parents[2]
TMP = ROOT / "tmp"
FAMILIES = {
    "drawio-full": "krr-drawio-full",
    "drawio-ci": "krr-drawio-ci",
    "html-fidelity": "html-fidelity-runs",
    "html-stage90": "html-performance-stage90",
    "scratch": "validation-scratch",
}
NESTED_FAMILIES = frozenset({"html-fidelity", "html-stage90", "scratch"})
ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")


def _canonical(path: Path) -> Path:
    return path.resolve(strict=False)


def _is_symlinked(path: Path, boundary: Path | None = None) -> bool:
    current = path
    while current != current.parent and (boundary is None or current != boundary):
        if current.is_symlink():
            return True
        current = current.parent
    return False


def validate_output(family: str, value: str, root: Path = ROOT) -> Path:
    if family not in FAMILIES:
        raise ValueError(f"unknown family: {family}")
    root = root.resolve()
    output = Path(value)
    if not output.is_absolute():
        output = root / output
    tmp = _canonical(root / "tmp")
    if ".." in output.parts or _is_symlinked(output, tmp):
        raise ValueError("output path must not traverse links")
    output = _canonical(output)
    if (root / "tmp").is_symlink() or not output.is_relative_to(tmp):
        raise ValueError("output must be below the repository tmp directory")
    if family in NESTED_FAMILIES:
        namespace = tmp / FAMILIES[family]
    else:
        namespace = tmp
    if output.parent != namespace:
        raise ValueError("output is outside the family namespace")
    expected = FAMILIES[family]
    identifier = output.name if family in NESTED_FAMILIES else output.name.removeprefix(expected + ".")
    if not ID_RE.fullmatch(identifier) or (family not in NESTED_FAMILIES and not output.name.startswith(expected + ".")):
        raise ValueError("output name is not a managed unique run name")
    if _is_symlinked(output.parent, tmp) or output.exists() or output.is_symlink():
        raise ValueError("output must be a new, non-symlink path")
    return output


def _marker(path: Path) -> Path:
    return path.parent / f".{path.name}.managed.json"


def _lease(path: Path) -> Path:
    return _marker(path).with_suffix(".lease")


def _open_lease(output: Path, *, create: bool = False) -> int:
    import fcntl

    flags = os.O_RDWR | os.O_NOFOLLOW
    if create:
        flags |= os.O_CREAT | os.O_EXCL
    descriptor = os.open(_lease(output), flags, 0o600)
    try:
        fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        os.close(descriptor)
        raise
    return descriptor


def _references(root: Path, family: str) -> list[Path]:
    raw = os.environ.get("CARGO_CAPACITY_PROTECTED_REFS")
    values: object = json.loads(raw) if raw is not None else []
    if not isinstance(values, list):
        raise ValueError("CARGO_CAPACITY_PROTECTED_REFS must be a JSON array")
    refs: list[Path] = []
    for item in values:
        if not isinstance(item, str) or not Path(item).is_absolute():
            raise ValueError("protected references must be absolute paths")
        refs.append(Path(item).resolve(strict=False))
    if family == "scratch":
        # 使い捨ての出力に対する再利用予約は、明示された保護参照から取得する。
        return refs
    # 測定の現行基準・候補が原本に束縛される場合は、そのrun全体を保護する。
    tmp = root / "tmp"
    retained = tmp / "html-performance-retained"
    if retained.is_symlink():
        raise ValueError("retained measurement directory is a symlink")
    held: set[Path] = set()
    for manifest in retained.glob("*/measurement/bundle/bundle.json"):
        if manifest.is_symlink() or manifest.resolve() != manifest:
            raise ValueError("invalid retained manifest path")
        content: object = json.loads(manifest.read_text(encoding="utf-8"))
        if not isinstance(content, dict) or not isinstance(content.get("files"), list):
            raise ValueError("invalid retained measurement manifest")
        for row in content["files"]:
            if not isinstance(row, dict) or not isinstance(row.get("originalPath"), str):
                continue
            path = Path(row["originalPath"])
            if not path.is_absolute() or not path.is_relative_to(tmp):
                continue
            parts = path.relative_to(tmp).parts
            if len(parts) >= 2 and parts[0] in (FAMILIES["html-fidelity"], FAMILIES["html-stage90"]):
                held.add(tmp / parts[0] / parts[1])
            elif parts and parts[0].startswith((FAMILIES["drawio-full"] + ".", FAMILIES["drawio-ci"] + ".")):
                held.add(tmp / parts[0])
    return refs + sorted(held)


def _overlaps(path: Path, references: list[Path]) -> bool:
    return any(path == ref or path in ref.parents or ref in path.parents for ref in references)


def _write_marker(path: Path, data: dict[str, object]) -> None:
    marker = _marker(path)
    if marker.is_symlink() or not marker.is_file():
        raise ValueError("managed marker identity changed")
    temporary = marker.with_name(marker.name + f".{os.getpid()}.tmp")
    with temporary.open("x", encoding="utf-8") as stream:
        json.dump(data, stream, sort_keys=True)
    os.replace(temporary, marker)


def _read_marker(path: Path) -> dict[str, object] | None:
    if path.is_symlink():
        raise ValueError("managed marker is a symlink")
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return value if isinstance(value, dict) else None


def _remove_owned(path: Path, marker: Path) -> None:
    if marker != _marker(path) or marker.is_symlink() or not marker.is_file() or path.is_symlink() or path.resolve() != path:
        raise ValueError("managed cleanup identity changed")
    if path.is_dir():
        shutil.rmtree(path)
    elif path.exists():
        path.unlink()
    marker.unlink()
