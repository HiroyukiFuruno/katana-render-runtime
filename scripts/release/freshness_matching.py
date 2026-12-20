from __future__ import annotations

import re

from freshness_model import (
    Version,
    Package,
)
from freshness_requirements import (
    _CARGO_PRERELEASE_REQUIREMENT,
    _parse_cargo_requirement,
)


def cargo_requirement_matches(requirement: str, version: Version) -> bool:
    """Return whether ``version`` satisfies a supported Cargo requirement."""
    terms = _parse_cargo_requirement(requirement)
    # Cargo prereleases only match when the requirement explicitly names a
    # prerelease for the identical release tuple.  Enforce this before each
    # comparator: a broad upper/lower bound must not admit a different tuple.
    if not version.stable and not any(
        term.prerelease is not None and term.prerelease.parts == version.parts
        for term in terms
    ):
        return False
    for term in terms:
        operator = term.operator
        parts = term.parts
        padded_parts = (*parts, 0, 0, 0)
        candidate = term.prerelease or Version(
            (padded_parts[0], padded_parts[1], padded_parts[2]), True, ()
        )
        prefix_matches = version.parts[:len(parts)] == parts
        if operator == "*":
            # A Cargo wildcard is an exact prefix range: `1.2.*` accepts
            # 1.2.x but must reject 1.3.0.
            allowed = prefix_matches
        elif operator == "=":
            allowed = version == candidate if term.prerelease is not None else prefix_matches
        elif operator == "^" or operator == "":
            if version < candidate:
                allowed = False
            elif parts[0] > 0:
                allowed = version.parts[0] == parts[0]
            elif len(parts) == 1:
                allowed = version.parts[0] == 0
            elif parts[1] > 0:
                allowed = version.parts[:2] == parts[:2]
            elif len(parts) == 2:
                allowed = version.parts[:2] == parts[:2]
            else:
                allowed = prefix_matches
        elif operator == "~":
            # `~1` is bounded by the major tuple, while `~1.2` and
            # `~1.2.3` are bounded by the major/minor tuple.
            allowed = version >= candidate and (
                version.parts[0] == parts[0]
                and (len(parts) == 1 or version.parts[1] == parts[1])
            )
        elif operator == ">=":
            allowed = version >= candidate
        elif operator == ">":
            # Cargo compares a partial strict lower bound at its supplied
            # precision: `>1.2` starts at 1.3.0 and `>1` starts at 2.0.0.
            allowed = (
                version.parts[:len(parts)] > parts
                if len(parts) < 3
                else version > candidate
            )
        elif operator == "<=":
            # Cargo treats a partial inclusive upper bound as applying to the
            # supplied precision: `<=1` includes 1.x and `<=1.2` includes
            # 1.2.x.  A fully specified bound retains normal semver ordering.
            allowed = (
                version.parts[:len(parts)] <= parts
                if len(parts) < 3
                else version <= candidate
            )
        elif operator == "<":
            allowed = version < candidate
        else:  # pragma: no cover - _CARGO_REQUIREMENT_TERM constrains this.
            raise ValueError(f"unsupported Cargo version requirement: {requirement!r}")
        if not allowed:
            return False
    return True


def cargo_requirement_anchor(requirement: str) -> str:
    """Choose a stable display anchor for a compound Cargo requirement."""
    lower_bounds = [
        term.parts for term in _parse_cargo_requirement(requirement)
        if term.parts and term.operator in {"", "*", "^", "~", "=", ">", ">="}
    ]
    parts = max(lower_bounds, default=(), key=lambda value: (*value, *(0 for _ in range(3 - len(value)))))
    return ".".join(str(part) for part in (*parts, *(0 for _ in range(3 - len(parts)))))


def cargo_requirement_package(name: str, requirement: str) -> Package:
    """Translate a Cargo requirement into the release freshness model."""
    prerelease_match = _CARGO_PRERELEASE_REQUIREMENT.fullmatch(requirement)
    if prerelease_match is not None:
        # Preserve the prerelease so Cargo's special prerelease matching rules
        # are evaluated instead of treating it as a stable numeric anchor.
        current = prerelease_match.group("version")
        Version.parse(current)
        return Package(
            "Rust manifest dependency",
            name,
            current,
            requirement_operator=prerelease_match.group("operator") or "",
            cargo_requirement=requirement,
        )
    match = re.fullmatch(r"(=|\^|~)?([0-9]+)(?:\.([0-9]+))?(?:\.([0-9]+))?", requirement)
    if match is None:
        current = cargo_requirement_anchor(requirement)
        Version.parse(current)
        return Package("Rust manifest dependency", name, current, requirement_operator="compound", cargo_requirement=requirement)

    operator = match.group(1)
    major = int(match.group(2))
    minor = match.group(3)
    patch = match.group(4)
    incompatible_prefix_length: int | None = None
    if operator == "~":
        incompatible_prefix_length = 1 if minor is None else 2
    elif operator == "^" or operator is None:
        if major > 0 or minor is None:
            incompatible_prefix_length = 1
        elif int(minor) > 0 or patch is None:
            incompatible_prefix_length = 2
        else:
            incompatible_prefix_length = 3
    elif operator == "=":
        # Cargo treats partial exact requirements as a prefix: `=1.2`
        # accepts 1.2.x but must reject a newly available 1.3.
        incompatible_prefix_length = len([part for part in (match.group(2), minor, patch) if part is not None])
    elif minor is None:
        incompatible_prefix_length = 1
    elif patch is None:
        incompatible_prefix_length = 1 if major > 0 else 2
    current = ".".join((match.group(2), minor or "0", patch or "0"))
    Version.parse(current)
    return Package("Rust manifest dependency", name, current, incompatible_prefix_length, operator)
