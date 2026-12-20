import fs from "node:fs";
import path from "node:path";
import { generatedRustContract } from "./owned-generated-assets";
import { hasBunTests, hasPlaywrightTests } from "./owned-javascript";
import { mathJaxUnusedAuditBinding } from "./owned-mathjax-audit";
import { metadata } from "./owned-metadata";
import { moonCacheFixtureBinding } from "./owned-moon-binding";
import { unitIssues } from "./owned-moon-dag";
import { parserBodyOnloadBinding } from "./owned-parser-binding";
import { performanceHarnessContract } from "./owned-performance-binding";
import { PLAYWRIGHT_MACOS_PRODUCER_TEST, PLAYWRIGHT_TESTS } from "./owned-playwright-paths";
import {
  playwrightIssues,
  playwrightMacosRegistered,
  playwrightRegistered,
} from "./owned-playwright-routes";
import type { OwnedValidationIssue, OwnedValidationReport } from "./owned-report";
import { rustMembers } from "./owned-rust-workspace";
import { readOwnedRepositoryIndex } from "./owned-source-inventory";
import { parserBodyOnloadTypeScopes } from "./owned-type-scopes";
import { unitRegistered } from "./owned-unit-lane";
import { nativeWidthHashFactsBinding } from "./owned-width-binding";

function routeMetadata(directory: string) {
  const root = fs.realpathSync(directory);
  const index = readOwnedRepositoryIndex(root);
  const tracked = new Set(index.tracked);
  const visible = new Set([...index.tracked, ...index.untracked]);
  return metadata(root, index, tracked, visible);
}

export function inspectNativeWidthHashRoute(directory: string): {
  facts: OwnedValidationReport["nativeWidthHashFacts"];
  issues: OwnedValidationIssue[];
} {
  const { context, verifyExternalTools } = routeMetadata(directory);
  const facts = nativeWidthHashFactsBinding(context);
  verifyExternalTools();
  return { facts, issues: context.issues };
}

export function inspectStandalonePerformanceRoute(directory: string): {
  binding: OwnedValidationReport["standalonePerformanceHarness"] | undefined;
  issues: OwnedValidationIssue[];
} {
  const { context, verifyExternalTools } = routeMetadata(directory);
  const report: Pick<OwnedValidationReport, "standalonePerformanceHarness"> = {};
  performanceHarnessContract(context, rustMembers(context), report);
  verifyExternalTools();
  return { binding: report.standalonePerformanceHarness, issues: context.issues };
}

export function inspectPlaywrightRoute(directory: string): {
  units: string[];
  localRegistered: boolean;
  ciRegistered: boolean;
  macosLocalRegistered: boolean;
  macosCiRegistered: boolean;
  issues: OwnedValidationIssue[];
} {
  const { context, verifyExternalTools } = routeMetadata(directory);
  const units = [...PLAYWRIGHT_TESTS, PLAYWRIGHT_MACOS_PRODUCER_TEST].filter(
    (name) =>
      context.visible.has(name) &&
      fs.existsSync(path.join(context.root, name)) &&
      hasPlaywrightTests(context.read(name)),
  );
  playwrightIssues(context);
  unitIssues(context, { bun: [], python: [], playwright: units });
  const localRegistered = playwrightRegistered(context, context.local);
  const ciRegistered = playwrightRegistered(context, context.ci);
  const macosLocalRegistered = playwrightMacosRegistered(context, context.local);
  const macosCiRegistered = playwrightMacosRegistered(context, context.ci);
  verifyExternalTools();
  return {
    units,
    localRegistered,
    ciRegistered,
    macosLocalRegistered,
    macosCiRegistered,
    issues: context.issues,
  };
}

export function inspectGeneratedRustCheckRoute(directory: string): {
  local: boolean;
  ci: boolean;
  paths: string[];
  inputCount: number;
  inputDigest: string;
  issues: OwnedValidationIssue[];
} {
  const { context, verifyExternalTools } = routeMetadata(directory);
  const { local, ci, paths, inputCount, inputDigest } = generatedRustContract(
    context,
    context.visible,
  );
  verifyExternalTools();
  return { local, ci, paths, inputCount, inputDigest, issues: context.issues };
}

export function inspectMathJaxUnusedAuditRoute(directory: string): {
  binding: OwnedValidationReport["mathJaxUnusedAudit"];
  localTestRegistered: boolean;
  ciTestRegistered: boolean;
  issues: OwnedValidationIssue[];
} {
  const { context, verifyExternalTools } = routeMetadata(directory);
  const binding = mathJaxUnusedAuditBinding(context);
  const localTestRegistered = unitRegistered(context, binding.testPath, "bun", context.local);
  const ciTestRegistered = unitRegistered(context, binding.testPath, "bun", context.ci);
  verifyExternalTools();
  return { binding, localTestRegistered, ciTestRegistered, issues: context.issues };
}

export function inspectMoonCacheFixtureRoute(directory: string): {
  binding: OwnedValidationReport["moonCacheFixture"];
  bunUnitRegistered: boolean;
  issues: OwnedValidationIssue[];
} {
  const { context, verifyExternalTools } = routeMetadata(directory);
  const binding = moonCacheFixtureBinding(context);
  context.moonCacheFixtureBinding = binding;
  const bunUnitRegistered =
    hasBunTests(context.read(binding.path)) &&
    unitRegistered(context, binding.path, "bun", context.local) &&
    unitRegistered(context, binding.path, "bun", context.ci);
  verifyExternalTools();
  return { binding, bunUnitRegistered, issues: context.issues };
}

export function inspectParserBodyOnloadRoute(directory: string): {
  binding: OwnedValidationReport["parserBodyOnload"];
  issues: OwnedValidationIssue[];
} {
  const { context, pkg, biome, verifyExternalTools } = routeMetadata(directory);
  const binding = parserBodyOnloadBinding(context, biome, parserBodyOnloadTypeScopes(context, pkg));
  verifyExternalTools();
  return { binding, issues: context.issues };
}
