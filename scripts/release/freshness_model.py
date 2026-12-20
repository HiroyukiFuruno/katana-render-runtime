from __future__ import annotations

import re
from dataclasses import dataclass
from functools import total_ordering




@total_ordering
@dataclass(frozen=True)
class Version:
    parts: tuple[int, int, int]
    stable: bool
    prerelease: tuple[tuple[int, int | str], ...]

    def __lt__(self, other: object) -> bool:
        if not isinstance(other, Version):
            return NotImplemented
        if self.parts != other.parts:
            return self.parts < other.parts
        if self.stable != other.stable:
            return not self.stable
        for index in range(min(len(self.prerelease), len(other.prerelease))):
            left, right = self.prerelease[index], other.prerelease[index]
            if left == right:
                continue
            left_kind, left_value = left
            right_kind, right_value = right
            if left_kind != right_kind:
                # SemVer では数値の prerelease identifier を非数値より前に置く。
                return left_kind < right_kind
            if isinstance(left_value, int) and isinstance(right_value, int):
                return left_value < right_value
            if isinstance(left_value, str) and isinstance(right_value, str):
                return left_value < right_value
            raise TypeError("prerelease identifier kind does not match its value")
        # それまで同一なら、identifier が短い prerelease の優先度を下げる。
        return len(self.prerelease) < len(other.prerelease)

    @classmethod
    def parse(cls, value: str) -> Version:
        number = r"(?:0|[1-9][0-9]*)"
        identifier = r"[0-9A-Za-z-]+"
        match = re.fullmatch(
            rf"({number})\.({number})\.({number})(?:-({identifier}(?:\.{identifier})*))?(?:\+{identifier}(?:\.{identifier})*)?",
            value,
        )
        if match is None:
            raise ValueError(f"unsupported semantic version: {value!r}")
        identifiers = match.group(4).split(".") if match.group(4) else []
        if any(item.isdigit() and len(item) > 1 and item.startswith("0") for item in identifiers):
            raise ValueError(f"unsupported semantic version: {value!r}")
        prerelease = tuple((0, int(item)) if item.isdigit() else (1, item) for item in identifiers)
        major, minor, patch = match.group(1, 2, 3)
        if major is None or minor is None or patch is None:
            raise ValueError(f"unsupported semantic version: {value!r}")
        return cls((int(major), int(minor), int(patch)), not identifiers, prerelease)


@dataclass(frozen=True)
class Package:
    ecosystem: str
    name: str
    current: str
    incompatible_prefix_length: int | None = None
    requirement_operator: str | None = None
    cargo_requirement: str | None = None
    skia_hold_candidate: bool = False
    ast_lint_hold_candidate: bool = False
    mermaid_sankey_hold_candidate: bool = False


@dataclass(frozen=True)
class AlternateRegistryDependency:
    package: Package
    registry: str
