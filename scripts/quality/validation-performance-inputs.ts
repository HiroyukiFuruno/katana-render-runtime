import { expect, test } from "bun:test";
import { inspectStandalonePerformanceRoute } from "./owned-validation-contract";
import {
  performanceHarnessFixture,
  performanceHarnessRecipes,
} from "./validation-performance-recipe";
import { actualRecipeBody } from "./validation-recipe-headers";

function changeClippyRoute(label: string) {
  const actual = actualRecipeBody("lint");
  const clippy = actual
    .split("\n")
    .find((line) => line.includes("--check-domain root -- {{CARGO}} clippy"));
  const admission = "just capacity-admission; " + "\\";
  const harness = 'just performance-harness-lint "$retained_profile_arg"';
  if (!clippy) throw new Error("root Clippy command is missing from the real recipe");
  const admissionLines = actual.split("\n").filter((line) => line === admission);
  expect(admissionLines).toHaveLength(2);
  const finalAdmissionIndex = actual.lastIndexOf(admission);
  expect(actual).toContain(harness);
  const mutated =
    label === "root Clippy command missing"
      ? actual.replace(clippy, "")
      : label === "first capacity admission missing"
        ? actual.replace(`${admission}\n`, "")
        : label === "final capacity admission missing"
          ? actual.slice(0, finalAdmissionIndex) +
            actual.slice(finalAdmissionIndex + admission.length)
          : label === "both capacity admissions after Clippy"
            ? actual.replace(`${admission}\n${clippy}`, `${clippy}\n${admission}`)
            : actual.replace(clippy, `${clippy}\necho cargo clippy`);
  return { actual, mutated };
}

export function validationPerformanceInputs(): void {
  test.each(["missing middle", "missing final", "reordered", "duplicate"])(
    "performance Clippy rejects %s admission",
    (variant) => {
      const root = performanceHarnessFixture();
      const lines = actualRecipeBody("performance-harness-lint").split("\n");
      const middle = lines.findIndex((line) => line.trim() === "just capacity-admission; " + "\\");
      const final = lines.findIndex((line) => line.trim() === "just capacity-admission");
      const candidate = lines.findIndex((line) =>
        line.includes("--check-domain performance-candidate"),
      );
      const admission = lines[middle];
      const candidateLine = lines[candidate];
      if (middle < 0 || final < 0 || candidate < 0 || !admission || !candidateLine)
        throw new Error("performance admission fixture is incomplete");
      if (variant === "missing middle") lines.splice(middle, 1);
      else if (variant === "missing final") lines.splice(final, 1);
      else if (variant === "duplicate") lines.splice(middle, 0, admission);
      else {
        lines[middle] = candidateLine;
        lines[candidate] = admission;
      }
      performanceHarnessRecipes(root, { "performance-harness-lint": lines.join("\n") });
      expect(inspectStandalonePerformanceRoute(root).issues).toContainEqual(
        expect.objectContaining({
          code: "performance-harness-recipe-unverified",
          path: "performance-harness-lint",
        }),
      );
    },
  );

  test("coverage parent collects performance before the final root report", () => {
    const root = performanceHarnessFixture();
    const original = actualRecipeBody("coverage");
    const ordered =
      "just performance-harness-coverage\njust root-test-and-coverage\njust coverage-result-check";
    expect(original).toContain(ordered);
    const reversed = original.replace(
      ordered,
      "just root-test-and-coverage\njust performance-harness-coverage\njust coverage-result-check",
    );
    expect(reversed).not.toBe(original);
    performanceHarnessRecipes(root, { coverage: reversed });
    expect(inspectStandalonePerformanceRoute(root).issues).toContainEqual(
      expect.objectContaining({ code: "performance-harness-parent-unverified", path: "coverage" }),
    );
  });

  test.each([
    ["retention argument", '--retain-profile "$retained_profile"', ""],
    ["physical directory check", '&& ! -L "$retained_profile"', ""],
    ["profile path", "target/llvm-cov-target/krr-coverage", "target/debug"],
    ["required admission", "--require-capacity", ""],
    ["JSON observation", "--print-json", ""],
    ["extra command", "--print-json", "--print-json; echo success"],
    ["retained args forwarding", `\${retained_args[@]+"\${retained_args[@]}"}`, '""'],
  ])("capacity admission rejects changed COV retention contract: %s", (_label, before, after) => {
    const root = performanceHarnessFixture();
    const actual = actualRecipeBody("capacity-admission", true);
    expect(actual).toContain(before);
    const mutated = actual.replace(before, after);
    expect(mutated).not.toBe(actual);
    performanceHarnessRecipes(root, { "capacity-admission": mutated });
    expect(inspectStandalonePerformanceRoute(root).issues).toContainEqual(
      expect.objectContaining({
        code: "capacity-admission-unverified",
        path: "capacity-admission",
      }),
    );
  });

  test.each([
    "root Clippy command missing",
    "first capacity admission missing",
    "final capacity admission missing",
    "both capacity admissions after Clippy",
    "extra command after Clippy",
  ])("root Clippy route rejects %s", (label) => {
    const root = performanceHarnessFixture();
    const { actual, mutated } = changeClippyRoute(label);
    expect(mutated).not.toBe(actual);
    performanceHarnessRecipes(root, { lint: mutated });
    expect(inspectStandalonePerformanceRoute(root).issues).toContainEqual(
      expect.objectContaining({ code: "performance-harness-recipe-unverified", path: "lint" }),
    );
  });

  test.each([
    ["profile path", "target/llvm-cov-target/krr-coverage", "target/debug"],
    ["check domain", "--check-domain root", "--check-domain performance-baseline"],
    ["physical-directory guard", '&& ! -L "$retained_profile"', ""],
    ["retention flag", '--retain-profile "$retained_profile"', "--retain-build-profile debug"],
  ])("root Clippy route rejects changed retention contract: %s", (_label, before, after) => {
    const root = performanceHarnessFixture();
    const actual = actualRecipeBody("lint");
    expect(actual).toContain(before);
    const mutated = actual.replace(before, after);
    expect(mutated).not.toBe(actual);
    performanceHarnessRecipes(root, { lint: mutated });
    expect(inspectStandalonePerformanceRoute(root).issues).toContainEqual(
      expect.objectContaining({ code: "performance-harness-recipe-unverified", path: "lint" }),
    );
  });
}
