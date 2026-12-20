from __future__ import annotations

import importlib
import importlib.util
import sys
from pathlib import Path
from types import ModuleType
from typing import TypedDict
from unittest.mock import patch

MODULE_PATH = Path(__file__).with_name("verify_dependency_freshness.py")
MODULE_SPEC = importlib.util.spec_from_file_location("verify_dependency_freshness", MODULE_PATH)
assert MODULE_SPEC is not None and MODULE_SPEC.loader is not None
freshness = importlib.util.module_from_spec(MODULE_SPEC)
sys.modules[MODULE_SPEC.name] = freshness
MODULE_SPEC.loader.exec_module(freshness)


class MetadataDependency(TypedDict, total=False):
    name: str
    rename: str | None
    pkg: str
    req: str
    source: str
    kind: str | None
    target: str | None
    dep_kinds: list[dict[str, str | None]]


class MetadataPackage(TypedDict, total=False):
    id: str
    name: str
    version: str
    source: str | None
    manifest_path: str
    dependencies: list[MetadataDependency]


class MetadataNode(TypedDict):
    id: str
    deps: list[MetadataDependency]


class MetadataResolve(TypedDict):
    nodes: list[MetadataNode]


class CargoMetadata(TypedDict):
    workspace_members: list[str]
    packages: list[MetadataPackage]
    resolve: MetadataResolve


def load_fallback_without_toml(module_name: str) -> ModuleType:
    fallback_spec = importlib.util.spec_from_file_location(module_name, MODULE_PATH)
    assert fallback_spec is not None and fallback_spec.loader is not None
    fallback = importlib.util.module_from_spec(fallback_spec)
    prior_module = sys.modules.get(module_name)
    sys.modules[module_name] = fallback
    original_resolver = importlib.import_module

    def reject_toml(name: str, package: str | None = None) -> ModuleType:
        if name in {"tomllib", "tomli"}:
            raise ModuleNotFoundError(name=name)
        return original_resolver(name, package)

    try:
        with patch.object(importlib, "import_module", reject_toml):
            fallback_spec.loader.exec_module(fallback)
    finally:
        if prior_module is None:
            sys.modules.pop(module_name, None)
        else:
            sys.modules[module_name] = prior_module
    return fallback
