import type { Format } from "./duplication-schema";
import type {
  MATHJAX_UNUSED_AUDIT_COMMAND,
  MATHJAX_UNUSED_AUDIT_RECIPE,
  MATHJAX_UNUSED_AUDIT_SOURCE,
  MATHJAX_UNUSED_AUDIT_TEST,
  MATHJAX_UNUSED_FACT_RECIPE,
  MATHJAX_UNUSED_STANDARD_GATE_COMMAND,
} from "./owned-asset-paths";
import type {
  MOON_CACHE_FIXTURE,
  MOON_CACHE_OWNER,
  MOON_CACHE_OWNER_AST,
} from "./owned-input-paths";
import type {
  NATIVE_WIDTH_HASH_RECIPE,
  NATIVE_WIDTH_HASH_SOURCE,
  NATIVE_WIDTH_HASH_TEST,
} from "./owned-input-sets";
import type {
  PARSER_BODY_CANONICAL,
  PARSER_BODY_HOST,
  PARSER_BODY_OUTPUT,
  PARSER_BODY_PRODUCER,
  PARSER_BODY_TEST,
} from "./owned-playwright-paths";

export interface OwnedValidationIssue {
  code: string;
  path: string;
  detail: string;
}
export interface OwnedValidationReport {
  schema: 1;
  staticContractOnly: true;
  sourceCount: number;
  sourceDigest: string;
  languageCounts: Record<Format, number>;
  units: { bun: string[]; python: string[]; playwright: string[] };
  javascriptEnvironments: Record<string, number>;
  javascriptTypeCoverage: {
    scope: "validation-tests-and-established-typed-product-boundaries";
    verification: "not-executed";
    wholeJavaScriptStrict: "not-claimed";
    mandatoryPaths: string[];
    profileMatchedPaths: string[];
    generatedBoundPaths: string[];
    deferredProductPaths: string[];
  };
  browserReferenceHelpers: {
    presentPaths: string[];
    consumerSources: { path: string; sha256: string | null }[];
    consumerVerified: boolean;
    typeProfile: string;
    typeProfileVerified: boolean;
    compiledOwnedSources: string[];
    compilerLibraryCount: number;
    closureVerified: boolean;
    inputDigest: string | null;
  };
  nativeWidthTrace: {
    path: string;
    present: boolean;
    consumerSources: { path: string; sha256: string | null }[];
    consumerVerified: boolean;
    typeProfile: string;
    typeProfileVerified: boolean;
    hostDeclaration: string;
  };
  verifiedAssets: number;
  generatedRustAssets: {
    paths: string[];
    inputCount: number;
    inputDigest: string;
    byteVerification: "not-executed";
    requiredCheck: "runtime-package-asset-check";
    localCheckRegistered: boolean;
    ciCheckRegistered: boolean;
  };
  moonCacheFixture: {
    path: typeof MOON_CACHE_FIXTURE;
    owner: typeof MOON_CACHE_OWNER;
    ownerAstHelper: typeof MOON_CACHE_OWNER_AST;
    ownerAstContract: "moon-owner-host-evidence-barrier-v3";
    fixtureSha256: string;
    ownerSha256: string;
    ownerAstHelperSha256: string;
    rootConfig: string;
    rootConfigSha256: string;
    fixtureVerified: boolean;
    ownerVerified: boolean;
    ownerAstVerified: boolean;
    rootDagVerified: boolean;
    localCheckRegistered: boolean;
    ciCheckRegistered: boolean;
  };
  parserBodyOnload: {
    path: typeof PARSER_BODY_OUTPUT;
    canonical: typeof PARSER_BODY_CANONICAL;
    hostDeclaration: typeof PARSER_BODY_HOST;
    producer: typeof PARSER_BODY_PRODUCER;
    unitTest: typeof PARSER_BODY_TEST;
    inputPaths: string[];
    inputDigest: string;
    outputSha256: string;
    producerVerified: boolean;
    biomeIncluded: boolean;
    canonicalTypeScope: boolean;
    producerTypeScope: boolean;
    outputTypeBoundary: "generated-from-strict-typescript";
    localCheckRegistered: boolean;
    ciCheckRegistered: boolean;
    localTestRegistered: boolean;
    ciTestRegistered: boolean;
    byteVerification: "not-executed";
  };
  mathJaxUnusedAudit: {
    sourcePath: typeof MATHJAX_UNUSED_AUDIT_SOURCE;
    testPath: typeof MATHJAX_UNUSED_AUDIT_TEST;
    auditRecipe: typeof MATHJAX_UNUSED_AUDIT_RECIPE;
    auditCommand: typeof MATHJAX_UNUSED_AUDIT_COMMAND;
    standardCommand: typeof MATHJAX_UNUSED_STANDARD_GATE_COMMAND;
    factRecipe: typeof MATHJAX_UNUSED_FACT_RECIPE;
    hostEvidenceExecutionVerified: false;
    inputPaths: string[];
    inputDigest: string;
    sourceSha256: string;
    localCheckRegistered: boolean;
    ciCheckRegistered: boolean;
    commandVerified: boolean;
    inputSelectionVerified: boolean;
    standardCommandVerified: boolean;
    standardLocalCheckRegistered: boolean;
    standardCiCheckRegistered: boolean;
  };
  nativeWidthHashFacts: {
    sourcePath: typeof NATIVE_WIDTH_HASH_SOURCE;
    testPath: typeof NATIVE_WIDTH_HASH_TEST;
    factRecipe: typeof NATIVE_WIDTH_HASH_RECIPE;
    auditRecipe: typeof MATHJAX_UNUSED_AUDIT_RECIPE;
    inputPaths: string[];
    inputDigest: string;
    factRecipeVerified: boolean;
    testCommandVerified: boolean;
    localCheckRegistered: boolean;
    ciCheckRegistered: boolean;
    nativeExecutionVerified: false;
    performanceVerified: false;
  };
  standalonePerformanceHarness?: {
    inputPaths: string[];
    inputDigest: string;
    localCoverageRegistered: boolean;
    ciCoverageRegistered: boolean;
    verification: "not-executed";
  };
  issues: OwnedValidationIssue[];
  limitations: string[];
}
