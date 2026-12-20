import { describe, expect, test } from "bun:test";
import fs from "node:fs";
import { auditRuntimeUnused } from "./runtime-unused-check";
import { incompleteUnusedConsumers, runtimeUnusedContexts } from "./runtime-unused-contexts";
import { unusedCallbackTests } from "./unused-callback-tests";
import { unusedDeterminismTests } from "./unused-determinism-tests";
import { unusedFunctionInvocationTests } from "./unused-function-invocation-tests";
import { unusedFunctionMetadataTests } from "./unused-function-metadata-tests";
import { unusedFunctionRouteTests } from "./unused-function-route-tests";
import { unusedMathjaxBoundaryTests } from "./unused-mathjax-boundary-tests";
import { unusedMathjaxGraphTests } from "./unused-mathjax-graph-tests";
import { unusedMathjaxIdentityTests } from "./unused-mathjax-identity-tests";
import { unusedMathjaxMapTests } from "./unused-mathjax-map-tests";
import { unusedOriginCoverageTests } from "./unused-origin-coverage-tests";
import { unusedOriginDiagnosticTests } from "./unused-origin-diagnostic-tests";
import { unusedProviderTests } from "./unused-provider-tests";
import { unusedSizingBindingTests } from "./unused-sizing-binding-tests";
import { unusedSizingCallbackTests } from "./unused-sizing-callback-tests";
import { unusedSizingContractTests } from "./unused-sizing-contract-tests";
import { unusedSizingMappingTests } from "./unused-sizing-mapping-tests";
import { directory } from "./unused-source-fixture";
import { unusedStandardBiomeTests } from "./unused-standard-biome-tests";
import { unusedStandardDiagnosticsTests } from "./unused-standard-diagnostics-tests";
import { unusedStandardRouteTests } from "./unused-standard-route-tests";
import { unusedStrictContractTests } from "./unused-strict-contract-tests";
import { unusedStrictInputTests } from "./unused-strict-input-tests";
import { unusedWidthConsumerTests } from "./unused-width-consumer-tests";
import { registerNativeFixture } from "./unused-width-fixture";
import { unusedWidthMetadataTests } from "./unused-width-metadata-tests";
import { unusedWidthProjectionTests } from "./unused-width-projection-tests";
import { unusedWidthScriptMutationTests } from "./unused-width-script-mutation-tests";
import { unusedWidthScriptTests } from "./unused-width-script-tests";

test("standard unused context entry rejects malformed explicit classic input before inspection", () => {
  const root = fs.realpathSync(process.cwd());
  const inputs = { argv: ["--classic-normal-input", "{}"], env: {}, cwd: root, home: directory };
  expect(() => runtimeUnusedContexts(root, inputs)).toThrow();
});

test("standard unused audit entry never converts broken specified capture into missing success", async () => {
  const root = fs.realpathSync(process.cwd());
  const inputs = { argv: ["--classic-zenuml-input", "{}"], env: {}, cwd: root, home: directory };
  await expect(auditRuntimeUnused(root, directory, inputs)).rejects.toThrow();
});

test("MathJax static materializer proof leaves the other three consumers incomplete", () => {
  expect(incompleteUnusedConsumers).toHaveLength(3);
  expect(incompleteUnusedConsumers).not.toContain(
    "MathJax ESM consumer (Rust materializer and runtime route are not yet closed)",
  );
});

unusedMathjaxGraphTests();
unusedMathjaxBoundaryTests();
unusedMathjaxMapTests();
unusedMathjaxIdentityTests();
unusedOriginCoverageTests();
unusedOriginDiagnosticTests();
unusedProviderTests();
unusedCallbackTests();
unusedDeterminismTests();

describe("native width fixture", () => {
  registerNativeFixture();
  unusedWidthProjectionTests();
  unusedWidthScriptTests();
  unusedWidthScriptMutationTests();
  unusedWidthConsumerTests();
  unusedWidthMetadataTests();
});

unusedFunctionInvocationTests();
unusedFunctionRouteTests();
unusedFunctionMetadataTests();
unusedSizingBindingTests();
unusedSizingCallbackTests();
unusedSizingContractTests();
unusedSizingMappingTests();
unusedStrictInputTests();
unusedStrictContractTests();
unusedStandardBiomeTests();
unusedStandardRouteTests();
unusedStandardDiagnosticsTests();
