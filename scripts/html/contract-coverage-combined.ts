import { expect, test } from "bun:test";
import { replaceSources } from "./contract-base-fixtures";
import { localCoverageMoonFixture } from "./contract-coverage-root";
import { changeMoon } from "./contract-moon-fixtures";
import { checkHarnessContract, type HarnessSnapshot } from "./harness-contract";

export function combinedCoverageMoonFixture(): HarnessSnapshot {
  const snapshot = localCoverageMoonFixture();
  return snapshot;
}

export type CoverageFixtureMutation = (snapshot: HarnessSnapshot) => void;

export function replaceCoverageJustfile(
  snapshot: HarnessSnapshot,
  mutate: (source: string) => string,
): void {
  const before = snapshot.read("Justfile");
  if (before === undefined) throw new Error("Justfile fixture is missing");
  const after = mutate(before);
  expect(after).not.toBe(before);
  replaceSources(snapshot, { Justfile: after });
}

export const combinedCoverageFaults: Array<[string, CoverageFixtureMutation]> = [
  ["old unit leaf", (snapshot) => changeUnitCoverageLeaf(snapshot)],
  ["coverage mask", (snapshot) => replaceCoverageJustfile(snapshot, maskRootCoverage)],
  ["missing PlantUML dependency", (snapshot) => replaceCoverageJustfile(snapshot, removePlantUml)],
  ["coverage threshold", (snapshot) => replaceCoverageJustfile(snapshot, lowerCoverageThreshold)],
  ["missing asset dependency", (snapshot) => removeAssetDependency(snapshot)],
  ["performance profile missing", (snapshot) => changePerformanceProfile(snapshot, "missing")],
  ["performance profile wrong", (snapshot) => changePerformanceProfile(snapshot, "wrong")],
  ["performance wrapper bypass", (snapshot) => bypassPerformanceCoverageWrapper(snapshot)],
];

export function changeUnitCoverageLeaf(snapshot: HarnessSnapshot): void {
  changeMoon(snapshot, (tasks) => {
    const unit = tasks["unit-test"];
    if (!unit) throw new Error("fixture unit-test task missing");
    unit.command = ["just", "unit-test"];
  });
}

export function removeAssetDependency(snapshot: HarnessSnapshot): void {
  changeMoon(snapshot, (tasks) => {
    const unit = tasks["unit-test"];
    if (!unit) throw new Error("fixture unit-test task missing");
    unit.deps = [];
  });
}

export function maskRootCoverage(source: string): string {
  return source.replace(
    "python3 scripts/release/native_nextest_root_coverage.py",
    "echo python3 scripts/release/native_nextest_root_coverage.py",
  );
}

export function removePlantUml(source: string): string {
  return source.replace("root-test-and-coverage: plantuml-install", "root-test-and-coverage:");
}

export function lowerCoverageThreshold(source: string): string {
  return source.replace('"COVERAGE_MIN_LINES", "100"', '"COVERAGE_MIN_LINES", "99"');
}

export function changePerformanceProfile(
  snapshot: HarnessSnapshot,
  profile: "missing" | "wrong",
): void {
  replaceCoverageJustfile(snapshot, (source) =>
    source.replace(
      "--features baseline --locked --profile krr-coverage --ignore-filename-regex {{quote(COVERAGE_TEST_ONLY_IGNORE_FILENAME_REGEX)}} --json",
      profile === "missing"
        ? "--features baseline --locked --ignore-filename-regex {{quote(COVERAGE_TEST_ONLY_IGNORE_FILENAME_REGEX)}} --json"
        : "--features baseline --locked --profile wrong-profile --ignore-filename-regex {{quote(COVERAGE_TEST_ONLY_IGNORE_FILENAME_REGEX)}} --json",
    ),
  );
}

export function bypassPerformanceCoverageWrapper(snapshot: HarnessSnapshot): void {
  replaceCoverageJustfile(snapshot, (source) =>
    source.replace(
      "python3 scripts/hooks/run_locked_command.py --performance-coverage",
      "just performance-harness-coverage-run",
    ),
  );
}
export function contractCoverageCombined(): void {
  test("combined coverage producer binds the root and performance arms", () => {
    expect(checkHarnessContract(combinedCoverageMoonFixture())).toEqual([]);
  });
}
