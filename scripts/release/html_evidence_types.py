from __future__ import annotations

from pathlib import Path
from typing import NamedTuple
from typing import Protocol
from typing import TypedDict
from collections.abc import Mapping
from collections.abc import Sequence


JsonObject = dict[str, object]
SourceRecords = dict[str, tuple[str, int]]
CATALOG_SOURCE_SUFFIX = ("tests", "fixtures", "html", "feature-catalog.json")

class GitQuery(Protocol):
    def __call__(self, root: Path, args: Sequence[str], input_bytes: bytes | None,
                 text: bool) -> str | bytes: ...


class FileReader(Protocol):
    def file(self, reference: object) -> Path: ...
    def json(self, reference: object) -> JsonObject: ...


class SharedCurrentSource(NamedTuple):
    root: Path
    head: str
    records: SourceRecords
    origin: Path


class SourceContract(TypedDict):
    head: str
    source: SourceRecords
    snapshot: str


class MemoryPolicyKwargs(TypedDict, total=False):
    memory_policy_version: str


def _memory_policy_kwargs(version: str | None) -> MemoryPolicyKwargs:
    return {"memory_policy_version": version} if version is not None else {}


class SourceEpochV3Validation(NamedTuple):
    """Context pins and projections authenticated by the v3 caller."""
    fixed_context_sha256: str
    before_context_sha256: str
    end_context_sha256: str
    fixed_projection: JsonObject
    before_projection: JsonObject
    end_projection: JsonObject


class ExpectedBuild(NamedTuple):
    harness: JsonObject
    runtime: JsonObject
    arm: str


class RustTool(NamedTuple):
    launcher: Path
    dispatcher: Path
    executable: Path
    resolution_argv: tuple[str, ...]


class RustupQuery(Protocol):
    def __call__(self, argv: Sequence[str], cwd: Path, environment: Mapping[str, str]) -> str: ...


class Percentiles(TypedDict):
    median: float
    p95: float


class RssPercentiles(Percentiles):
    max: float


class PhaseAggregate(TypedDict):
    sample_count: int
    elapsed_ms: Percentiles
    peak_rss_bytes: RssPercentiles


class ArmAggregate(TypedDict):
    arm: str | None
    viewport: object
    sample_count: int
    phases: dict[str, PhaseAggregate]


class ComparisonAggregate(TypedDict):
    measurement_executed: bool
    acceptance: bool
    reason: str
    viewport: object
    arms: dict[str, ArmAggregate]
    comparison: dict[str, dict[str, float]]
