from __future__ import annotations

import re
from dataclasses import dataclass

from freshness_model import (
    Version,
)


_CARGO_FULL_VERSION = (
    r"(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)"
    r"(?:-(?:[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?"
    r"(?:\+(?:[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?"
)
_CARGO_PRERELEASE_VERSION = (
    r"(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)"
    r"-(?:[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)"
    r"(?:\+(?:[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?"
)
_CARGO_REQUIREMENT_TERM = re.compile(
    r"\s*(?P<operator>\^|~|>=|<=|>|<|=)?\s*"
    rf"(?P<version>{_CARGO_FULL_VERSION}|(?:0|[1-9][0-9]*)(?:\.(?:0|[1-9][0-9]*|[xX*])){{0,2}}|[xX*])\s*"
)
_CARGO_PRERELEASE_REQUIREMENT = re.compile(
    r"(?P<operator>\^|~|>=|<=|>|<|=)?"
    rf"(?P<version>{_CARGO_PRERELEASE_VERSION})"
)


@dataclass(frozen=True)
class CargoRequirementTerm:
    operator: str
    parts: tuple[int, ...]
    prerelease: Version | None = None


def _cargo_requirement_parts(value: str) -> tuple[int, ...] | None:
    """Return the numeric prefix of a Cargo requirement term.

    Wildcards are valid only as a trailing suffix.  The caller retains the
    original term so that matching can preserve Cargo's partial-version
    semantics.
    """
    if value in {"*", "x", "X"}:
        return ()
    parts = value.split(".")
    numeric: list[int] = []
    wildcard_seen = False
    for part in parts:
        if part in {"*", "x", "X"}:
            wildcard_seen = True
            continue
        if wildcard_seen:
            raise ValueError(f"unsupported Cargo version requirement: {value!r}")
        numeric.append(int(part))
    return tuple(numeric)


def _parse_cargo_requirement(requirement: str) -> list[CargoRequirementTerm]:
    """Parse Cargo's comma-conjoined numeric requirement syntax.

    Cargo accepts comparison clauses and wildcard prefixes in addition to the
    short forms handled by the release policy's historical compatibility
    model.  Parse those clauses here rather than rejecting a valid manifest.
    """
    terms: list[CargoRequirementTerm] = []
    for raw_term in requirement.split(","):
        match = _CARGO_REQUIREMENT_TERM.fullmatch(raw_term)
        if match is None:
            raise ValueError(f"unsupported Cargo version requirement: {requirement!r}")
        operator = match.group("operator") or ""
        raw_version = match.group("version")
        # Cargo accepts SemVer build metadata in requirements, but SemVer
        # precedence ignores it.  Remove it only for requirement matching;
        # retain the original requirement on Package for Cargo resolution.
        version_without_build = raw_version.split("+", 1)[0]
        prerelease = (
            Version.parse(raw_version)
            if "-" in version_without_build
            else None
        )
        parts = (
            prerelease.parts
            if prerelease is not None
            else _cargo_requirement_parts(version_without_build)
        )
        assert parts is not None
        if operator and not parts:
            raise ValueError(f"unsupported Cargo version requirement: {requirement!r}")
        if (
            not operator
            and any(part in {"*", "x", "X"} for part in version_without_build.split("."))
        ):
            operator = "*"
        terms.append(CargoRequirementTerm(operator, parts, prerelease))
    if not terms:
        raise ValueError(f"unsupported Cargo version requirement: {requirement!r}")
    return terms


def _embedded_harfrust_requirement(requirement: object) -> tuple[int, int, int] | None:
    if not isinstance(requirement, str):
        return None
    try:
        terms = _parse_cargo_requirement(requirement.strip())
    except ValueError:
        return None
    if len(terms) != 1:
        return None
    term = terms[0]
    if term.prerelease is not None or term.operator not in {"", "^"}:
        return None
    if len(term.parts) not in {2, 3} or term.parts[:2] != (0, 12):
        return None
    major = term.parts[0]
    minor = term.parts[1]
    patch = term.parts[2] if len(term.parts) == 3 else 0
    return major, minor, patch
