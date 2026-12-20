import path from "node:path";
import { z } from "zod";
import { add, type ContractContext } from "./owned-context";
import { type PERFORMANCE_ARMS, PERFORMANCE_MANIFEST, strings } from "./owned-input-paths";
import { safeFile, safeRelative } from "./owned-type-projects";

export function rustMembers(context: ContractContext): string[] {
  const name = context.policy.rust?.workspace ?? "Cargo.toml";
  const manifest = z
    .object({
      workspace: z.object({ members: strings, exclude: strings.default([]) }),
      package: z.unknown().optional(),
    })
    .parse(Bun.TOML.parse(context.read(name)));
  const visible = context.index;
  const candidates = [...visible.tracked, ...visible.untracked]
    .filter((file) => file.endsWith("/Cargo.toml"))
    .map((file) => path.posix.dirname(file));
  const members: string[] = manifest.package ? ["."] : [];
  for (const pattern of manifest.workspace.members) {
    if (!safeRelative(pattern)) {
      add(context, "unsafe-workspace-member", name, pattern);
      continue;
    }
    const matchesPattern = candidates.filter(
      (member) =>
        new Bun.Glob(pattern).match(member) &&
        !manifest.workspace.exclude.some((exclude) => new Bun.Glob(exclude).match(member)),
    );
    if (matchesPattern.length === 0) add(context, "rust-workspace-member-missing", name, pattern);
    members.push(...matchesPattern);
  }
  for (const member of members) {
    const file = member === "." ? name : `${member}/Cargo.toml`;
    safeFile(context.root, file);
    if (!context.tracked.has(file)) add(context, "untracked-authority", file);
  }
  return [...new Set(members)].sort((left, right) => right.length - left.length);
}

const PERFORMANCE_TEST_ONLY_COVERAGE_REGEX = String.raw`(^|[/\\])scripts[/\\]html[/\\]performance-harness[/\\]src[/\\]([^/\\]+[/\\])*[^/\\]+(_tests|_test_support)\.rs$`;

export function performanceCoverageCommands(arm: (typeof PERFORMANCE_ARMS)[number]): string[] {
  const directory = `llvm-cov-performance-${arm}`;
  const domain = `performance-${arm}`;
  const cleanPrefix = `CARGO_TARGET_DIR="{{REPO_ROOT}}/target" CARGO_LLVM_COV_TARGET_DIR="{{REPO_ROOT}}/target/${directory}" python3 scripts/build/cargo_capacity_guard.py --coverage-domain ${domain} -- {{CARGO}} llvm-cov`;
  const prefix = `CARGO_TARGET_DIR="{{REPO_ROOT}}/target" CARGO_LLVM_COV_TARGET_DIR="{{REPO_ROOT}}/target/${directory}" python3 scripts/build/cargo_capacity_guard.py --coverage-collection-domain ${domain} -- {{CARGO}} llvm-cov`;
  const manifest = ` --manifest-path ${PERFORMANCE_MANIFEST}`;
  const selection = `--no-default-features --features ${arm}`;
  const report = `--ignore-filename-regex {{quote(COVERAGE_TEST_ONLY_IGNORE_FILENAME_REGEX)}} --json --output-path "{{REPO_ROOT}}/tmp/quality/standalone-performance-coverage/${arm}.json"`;
  const collector = `${prefix}${manifest} --workspace --all-targets ${selection} --locked --profile krr-coverage ${report}{{TEST_THREAD_ARGS}}`;
  return [`${cleanPrefix} clean${manifest} --workspace --locked`, collector];
}

export function performanceCoverageExclusionContract(context: ContractContext): boolean {
  const justfile = context.read("Justfile");
  const guard = context.read("scripts/build/cargo_capacity_guard.py");
  return (
    justfile.includes(
      `COVERAGE_TEST_ONLY_IGNORE_FILENAME_REGEX := "${PERFORMANCE_TEST_ONLY_COVERAGE_REGEX.replaceAll("\\", "\\\\")}"`,
    ) &&
    guard.includes(String.raw`r"(^|[/\\])scripts[/\\]html[/\\]performance-harness[/\\]src[/\\]"`) &&
    guard.includes(String.raw`r"([^/\\]+[/\\])*[^/\\]+(_tests|_test_support)\.rs$"`)
  );
}
export function localCoverageCommand(
  producer: "root" | "performance",
  phase: "begin" | "finish" | "validate",
): string {
  if (phase === "finish")
    return `python3 scripts/release/native_coverage_result_cli.py --repo "{{REPO_ROOT}}" local-collect-finish --producer ${producer} --producer-exit 0`;
  if (phase === "validate")
    return `python3 scripts/release/native_coverage_result_cli.py --repo "{{REPO_ROOT}}" local-collection-validate --producer ${producer}`;
  return `python3 scripts/release/native_coverage_result_cli.py --repo "{{REPO_ROOT}}" local-begin --producer ${producer}`;
}
