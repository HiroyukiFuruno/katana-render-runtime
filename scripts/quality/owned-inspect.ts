import fs from "node:fs";
import path from "node:path";
import { biomeBootstrapDispatchVerified, shellWords } from "../html/harness-contract-graph";
import { policySchema } from "./duplication-schema";
import { MATHJAX_TYPE_PROFILE } from "./mathjax-declaration-contract";
import { browserReferenceBinding } from "./owned-browser-binding";
import { add, json, registered, relative } from "./owned-context";
import { initialReport } from "./owned-initial-report";
import {
  BROWSER_REFERENCE_PROFILE,
  MOON_CACHE_FIXTURE,
  MOON_CACHE_OWNER,
} from "./owned-input-paths";
import { mathJaxUnusedAuditBinding } from "./owned-mathjax-audit";
import { metadata } from "./owned-metadata";
import { parserBodyOnloadBinding } from "./owned-parser-binding";
import { performanceHarnessContract } from "./owned-performance-binding";
import { PARSER_BODY_OUTPUT } from "./owned-playwright-paths";
import { playwrightIssues } from "./owned-playwright-routes";
import { pythonUnits } from "./owned-python-registration";
import type { OwnedValidationReport } from "./owned-report";
import { rustMembers } from "./owned-rust-workspace";
import { inspectSources, validateOwnedRepositorySources } from "./owned-scan";
import { readOwnedRepositoryIndex } from "./owned-source-inventory";
import { sha, staleIncludes } from "./owned-source-safety";
import { tomliRuffAuthority } from "./owned-tomli";
import { typeScopes } from "./owned-type-scopes";
import { unitIssues } from "./owned-unit-lane";
import { nativeWidthHashFactsBinding } from "./owned-width-binding";
import { nativeWidthTraceBinding } from "./owned-width-profile";

export function inspectOwnedValidationContract(directory: string): OwnedValidationReport {
  const root = fs.realpathSync(directory);
  const index = readOwnedRepositoryIndex(root);
  const tracked = new Set(index.tracked);
  const visible = new Set([...index.tracked, ...index.untracked]);
  const { context, pkg, biome, verifyExternalTools } = metadata(root, index, tracked, visible);
  const policy = policySchema.parse(json(root, "scripts/quality/duplication-policy.json"));
  const report = initialReport(context);
  const sources = validateOwnedRepositorySources(context, root, policy, tracked, visible, report);
  if (!sources) {
    verifyExternalTools();
    return report;
  }
  const { files, generated } = sources;
  staleIncludes(context, "biome.json", biome.files.includes);
  const types = typeScopes(context, pkg);
  report.parserBodyOnload = parserBodyOnloadBinding(context, biome, types);
  report.mathJaxUnusedAudit = mathJaxUnusedAuditBinding(context);
  report.nativeWidthHashFacts = nativeWidthHashFactsBinding(context);
  report.nativeWidthTrace = nativeWidthTraceBinding(context, types);
  report.browserReferenceHelpers = browserReferenceBinding(context, types);
  if (!registered(context, "biome")) add(context, "static-recipe-unregistered", "biome");
  if (
    shellWords(context.recipes.get("biome") ?? "").join("\0") !== "bun\0run\0biome" &&
    !biomeBootstrapDispatchVerified(context.recipes)
  )
    add(context, "biome-dispatch-unverified", "Justfile");
  const lintWords = shellWords(pkg.scripts.biome ?? "");
  if (
    lintWords[0] !== "biome" ||
    lintWords[1] !== "check" ||
    lintWords.slice(2).some((word) => ![".", "--error-on-warnings"].includes(word))
  )
    add(context, "biome-command-unverified", "package.json");
  const members = rustMembers(context);
  const digest = performanceHarnessContract(context, members, report);
  digest.push(...inspectSources(context, files, members, report, biome, types));
  digest.push(...generated.digest);
  digest.push(
    ...report.nativeWidthTrace.consumerSources.map((row) => `${row.path}\0${row.sha256}\n`),
  );
  if (report.browserReferenceHelpers.inputDigest)
    digest.push(`${BROWSER_REFERENCE_PROFILE}\0${report.browserReferenceHelpers.inputDigest}\n`);
  digest.push(
    ...report.browserReferenceHelpers.consumerSources.map((row) => `${row.path}\0${row.sha256}\n`),
  );
  if (context.mathJaxInputDigest)
    digest.push(`${MATHJAX_TYPE_PROFILE}\0${context.mathJaxInputDigest}\n`);
  digest.push(
    `${MOON_CACHE_FIXTURE}\0${report.moonCacheFixture.fixtureSha256}\n`,
    `${MOON_CACHE_OWNER}\0${report.moonCacheFixture.ownerSha256}\n`,
    `${report.moonCacheFixture.rootConfig}\0${report.moonCacheFixture.rootConfigSha256}\n`,
    `${PARSER_BODY_OUTPUT}\0${report.parserBodyOnload.outputSha256}\n`,
    `${PARSER_BODY_OUTPUT}.producer\0${report.parserBodyOnload.inputDigest}\n`,
  );
  digest.push(
    ...tomliRuffAuthority(
      context,
      files.filter((file) => path.extname(file) === ".py").map((file) => relative(root, file)),
    ),
  );
  report.units.python = pythonUnits(
    context,
    files.filter((file) => file.endsWith(".py")).map((file) => relative(root, file)),
  );
  playwrightIssues(context);
  unitIssues(context, report.units);
  report.sourceCount = files.length;
  report.sourceDigest = sha(digest.join(""));
  verifyExternalTools();
  return report;
}
