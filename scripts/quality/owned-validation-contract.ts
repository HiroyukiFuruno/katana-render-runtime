import { inspectOwnedValidationContract } from "./owned-inspect";

export { createContractRead } from "./owned-context";
export { MATHJAX_UNUSED_INPUTS, NATIVE_WIDTH_HASH_INPUTS } from "./owned-input-sets";
export { inspectOwnedValidationContract } from "./owned-inspect";
export type { OwnedValidationIssue, OwnedValidationReport } from "./owned-report";
export {
  inspectGeneratedRustCheckRoute,
  inspectMathJaxUnusedAuditRoute,
  inspectMoonCacheFixtureRoute,
  inspectNativeWidthHashRoute,
  inspectParserBodyOnloadRoute,
  inspectPlaywrightRoute,
  inspectStandalonePerformanceRoute,
} from "./owned-routes";

if (import.meta.main) {
  try {
    const report = inspectOwnedValidationContract(process.cwd());
    console.log(JSON.stringify(report, null, 2));
    if (report.issues.length > 0) process.exitCode = 1;
  } catch (error) {
    console.error(error instanceof Error ? error.message : String(error));
    process.exitCode = 1;
  }
}
