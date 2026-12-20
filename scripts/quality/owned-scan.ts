import path from "node:path";
import type { z } from "zod";
import { verifiedThirdPartyJavascript } from "./duplication-check";
import type { policySchema } from "./duplication-schema";
import { add, type ContractContext, relative, type TypeScope } from "./owned-context";
import { generatedRustContract } from "./owned-generated-assets";
import { hasBunTests, hasPlaywrightTests, scriptStatic } from "./owned-javascript";
import { maintainedSources, verifiedSvgEngineSources } from "./owned-maintained-sources";
import { moonCacheFixtureBinding } from "./owned-moon-binding";
import { rustStatic } from "./owned-performance-binding";
import type { biomeContract } from "./owned-policy-schemas";
import { pythonStatic } from "./owned-python";
import type { OwnedValidationReport } from "./owned-report";
import { collectOwnedSourcePaths, OWNED_SOURCE_FORMATS } from "./owned-source-inventory";
import { sha, sourceSafety } from "./owned-source-safety";

function recordEnvironment(report: OwnedValidationReport, environment: string | undefined): void {
  if (environment)
    report.javascriptEnvironments[environment] =
      (report.javascriptEnvironments[environment] ?? 0) + 1;
}

function recordScriptUnits(
  units: OwnedValidationReport["units"],
  name: string,
  source: string,
): void {
  if (hasBunTests(source)) units.bun.push(name);
  if (hasPlaywrightTests(source)) units.playwright.push(name);
}
export function inspectSources(
  context: ContractContext,
  files: string[],
  members: string[],
  report: OwnedValidationReport,
  biome: z.infer<typeof biomeContract>,
  types: TypeScope[],
): string[] {
  const digest: string[] = [];
  for (const file of files) {
    const name = relative(context.root, file);
    const language = OWNED_SOURCE_FORMATS[path.extname(name)];
    if (!language) throw new Error(`unsupported owned source: ${name}`);
    report.languageCounts[language] += 1;
    if (!context.tracked.has(name)) add(context, "untracked-source", name);
    const source = context.read(name);
    digest.push(`${name}\0${sha(source)}\n`);
    if (language === "rust") rustStatic(context, name, members);
    else if (language === "python") pythonStatic(context, name);
    else {
      const environment = scriptStatic(
        context,
        name,
        language,
        source,
        biome,
        types,
        report.javascriptTypeCoverage,
      );
      recordEnvironment(report, environment);
      recordScriptUnits(report.units, name, source);
    }
  }
  return digest;
}

export function validateOwnedRepositorySources(
  context: ContractContext,
  root: string,
  policy: z.infer<typeof policySchema>,
  tracked: Set<string>,
  visible: Set<string>,
  report: OwnedValidationReport,
): { files: string[]; generated: ReturnType<typeof generatedRustContract> } | undefined {
  const raw = [...new Set([...context.index.tracked, ...context.index.untracked])]
    .filter((name) => OWNED_SOURCE_FORMATS[path.extname(name)])
    .sort();
  if (!sourceSafety(context, raw)) return undefined;
  for (const name of raw) {
    if (!policy.roots.includes(name.split("/")[0] ?? ""))
      add(context, "unclassified-source-root", name);
  }
  const all = collectOwnedSourcePaths(root, { ...policy, excludes: [] });
  const upstream = verifiedThirdPartyJavascript(
    root,
    all,
    policy.assetManifest,
    policy.assetResourcesRoot,
    policy.assetSourceKinds,
  );
  for (const [file, evidence] of verifiedSvgEngineSources(context, all))
    upstream.set(file, evidence);
  if (!tracked.has(policy.assetManifest)) add(context, "untracked-authority", policy.assetManifest);
  const generated = generatedRustContract(context, visible);
  report.generatedRustAssets = {
    paths: generated.paths,
    inputCount: generated.inputCount,
    inputDigest: generated.inputDigest,
    byteVerification: "not-executed",
    requiredCheck: "runtime-package-asset-check",
    localCheckRegistered: generated.local,
    ciCheckRegistered: generated.ci,
  };
  report.moonCacheFixture = moonCacheFixtureBinding(context);
  const generatedAbsolutePaths = new Set(generated.paths.map((name) => path.resolve(root, name)));
  return {
    files: maintainedSources(
      context,
      policy.excludes,
      all,
      upstream,
      generatedAbsolutePaths,
      report,
    ),
    generated,
  };
}
