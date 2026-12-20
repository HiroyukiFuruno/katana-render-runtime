import { z } from "zod";
import { compositeActionClosure } from "../html/ci-action-sources";
import { add, type ContractContext, registered } from "./owned-context";
import { PERFORMANCE_RECIPES } from "./owned-input-paths";
import {
  exactPerformanceRecipe,
  expectedCapacityAdmissionRecipeLines,
  performanceRecipeCommands,
  rootLintCargoCommand,
} from "./owned-performance-recipes";
import { performanceCoverageExclusionContract } from "./owned-rust-workspace";
import { sha } from "./owned-source-safety";

function checkPerformanceRecipeCommands(context: ContractContext): void {
  if (!performanceCoverageExclusionContract(context))
    add(
      context,
      "performance-harness-recipe-unverified",
      "COVERAGE_TEST_ONLY_IGNORE_FILENAME_REGEX",
    );
  for (const [recipe, expected] of Object.entries(performanceRecipeCommands())) {
    if (!exactPerformanceRecipe(context, recipe, expected))
      add(context, "performance-harness-recipe-unverified", recipe);
  }
}
function performanceParentSuffix(lane: string, recipe: string): string[] {
  if (lane === "coverage")
    return [`just ${recipe}`, "just root-test-and-coverage", "just coverage-result-check"];
  if (lane === "lint") return [`just ${recipe} "$retained_profile_arg"`];
  return [`just ${recipe}`];
}
export function performanceRoutes(context: ContractContext): void {
  checkPerformanceRecipeCommands(context);
  if (
    !exactPerformanceRecipe(context, "capacity-admission", expectedCapacityAdmissionRecipeLines())
  )
    add(context, "capacity-admission-unverified", "capacity-admission");
  if (rootLintCargoCommand(context) === undefined)
    add(context, "performance-harness-recipe-unverified", "lint");
  for (const [lane, recipe] of Object.entries(PERFORMANCE_RECIPES)) {
    if (!registered(context, recipe))
      add(context, "performance-harness-recipe-unregistered", recipe);
    const parent = lane === "format" ? "fmt-check" : lane;
    const lines = (context.recipes.get(parent) ?? "").split("\n").map((line) => line.trim());
    const suffix = performanceParentSuffix(lane, recipe);
    if (lines.slice(-suffix.length).join("\0") !== suffix.join("\0"))
      add(context, "performance-harness-parent-unverified", parent);
  }
  const authority = context.read("Justfile");
  const declarations = [
    "REPO_ROOT := justfile_directory()",
    'COVERAGE_MIN_LINES := env_var_or_default("COVERAGE_MIN_LINES", "100")',
    'COVERAGE_MAX_UNCOVERED_LINES := env_var_or_default("COVERAGE_MAX_UNCOVERED_LINES", "0")',
  ];
  if (!declarations.every((line) => authority.split("\n").includes(line)))
    add(context, "performance-harness-configuration-unverified", "Justfile");
  const workflow = z
    .object({
      jobs: z.record(
        z.string(),
        z
          .object({
            steps: z.array(z.object({ run: z.string().optional() }).passthrough()).default([]),
          })
          .passthrough(),
      ),
    })
    .parse(Bun.YAML.parse(context.read(context.policy.ciWorkflow)));
  const actionClosure = compositeActionClosure(workflow, context.read);
  for (const detail of actionClosure.errors)
    add(context, "ci-action-contract", context.policy.ciWorkflow, detail);
  if (
    Object.values(workflow.jobs).some((job) =>
      job.steps.some((step) => /(?:^|\n)\s*cargo fmt(?:\s|$)/.test(step.run ?? "")),
    ) ||
    actionClosure.commands.some((command) => /(?:^|\n)\s*cargo fmt(?:\s|$)/.test(command))
  )
    add(context, "performance-harness-ci-format-bypass", context.policy.ciWorkflow);
}
export function performanceHarnessInputDigest(
  context: ContractContext,
  inputs: string[],
): string[] {
  const digest: string[] = [];
  for (const name of inputs) {
    if (!context.visible.has(name)) add(context, "performance-harness-input-missing", name);
    if (!context.tracked.has(name)) add(context, "untracked-authority", name);
    try {
      digest.push(`${name}\0${sha(context.read(name))}\n`);
    } catch {
      add(context, "performance-harness-input-unsafe", name);
    }
  }
  return digest;
}
