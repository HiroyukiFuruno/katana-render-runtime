import { z } from "zod";
import { shellWords } from "../html/harness-contract-graph";
import { add, type ContractContext, registered } from "./owned-context";
import {
  PERFORMANCE_HARNESS,
  PERFORMANCE_MANIFEST,
  PERFORMANCE_RECIPES,
} from "./owned-input-paths";
import { performanceManifestAndLock } from "./owned-performance-lock";
import { rootLintCargoCommand } from "./owned-performance-recipes";
import { performanceHarnessInputDigest, performanceRoutes } from "./owned-performance-routes";
import type { OwnedValidationReport } from "./owned-report";
import { sha } from "./owned-source-safety";

export function performanceHarnessContract(
  context: ContractContext,
  members: string[],
  report: Pick<OwnedValidationReport, "standalonePerformanceHarness">,
): string[] {
  const visible = [...context.visible].filter((name) => name.startsWith(`${PERFORMANCE_HARNESS}/`));
  if (
    visible.length === 0 &&
    !Object.values(PERFORMANCE_RECIPES).some((name) => context.recipes.has(name))
  )
    return [];
  const inputs = [
    ...new Set([
      PERFORMANCE_MANIFEST,
      `${PERFORMANCE_HARNESS}/Cargo.lock`,
      `${PERFORMANCE_HARNESS}/src/main.rs`,
      ...visible.filter((name) => name.endsWith(".rs")),
    ]),
  ].sort();
  const digest = performanceHarnessInputDigest(context, inputs);
  if (
    members.some(
      (member) =>
        member === "." ||
        member === PERFORMANCE_HARNESS ||
        PERFORMANCE_HARNESS.startsWith(`${member}/`) ||
        member.startsWith(`${PERFORMANCE_HARNESS}/`),
    )
  )
    add(context, "performance-harness-workspace-merged", PERFORMANCE_MANIFEST);
  if (visible.some((name) => name.endsWith("/Cargo.toml") && name !== PERFORMANCE_MANIFEST))
    add(context, "performance-harness-nested-workspace-unknown", PERFORMANCE_MANIFEST);
  try {
    performanceManifestAndLock(context, members);
  } catch (error) {
    add(
      context,
      "performance-harness-manifest-unverified",
      PERFORMANCE_MANIFEST,
      error instanceof Error ? error.message : String(error),
    );
  }
  try {
    performanceRoutes(context);
  } catch (error) {
    add(
      context,
      "performance-harness-recipe-unverified",
      "Justfile",
      error instanceof Error ? error.message : String(error),
    );
  }
  report.standalonePerformanceHarness = {
    inputPaths: inputs,
    inputDigest: sha(digest.join("")),
    localCoverageRegistered: context.local.has(PERFORMANCE_RECIPES.coverage),
    ciCoverageRegistered: context.ci.has(PERFORMANCE_RECIPES.coverage),
    verification: "not-executed",
  };
  return digest;
}

export function rustStatic(context: ContractContext, name: string, members: string[]): void {
  if (name.startsWith(`${PERFORMANCE_HARNESS}/`)) return;
  const member = members.find((root) => root === "." || name.startsWith(`${root}/`));
  if (!member) {
    add(context, "rust-workspace-scope-missing", name);
    return;
  }
  const manifest = z
    .object({ package: z.record(z.string(), z.unknown()).optional() })
    .parse(Bun.TOML.parse(context.read(member === "." ? "Cargo.toml" : `${member}/Cargo.toml`)));
  if (!manifest.package) add(context, "rust-member-package-missing", name);
  const lintBody = rootLintCargoCommand(context) ?? "";
  const lint = shellWords(lintBody);
  const command =
    /^RUSTFLAGS="-D warnings"\s+CARGO_TARGET_DIR="\{\{REPO_ROOT\}\}\/target"\s+python3 scripts\/build\/cargo_capacity_guard\.py \$\{retained_args\[@\]\+"\$\{retained_args\[@\]\}"\} --check-domain root -- (?:cargo|\{\{CARGO\}\}) clippy(?:\s|$)/.test(
      lintBody,
    );
  if (
    !["clippy", "--workspace", "--all-targets", "--all-features"].every((flag) =>
      lint.includes(flag),
    ) ||
    !command ||
    lint.some((word) =>
      /^(?:-p|--package|--exclude|--manifest-path|--no-default-features|--lib|--bin|--bins|--test|--tests|--example|--examples)(?:=|$)/.test(
        word,
      ),
    ) ||
    !registered(context, context.policy.rust?.lintRecipe ?? "")
  )
    add(context, "rust-lint-unregistered", name);
}
