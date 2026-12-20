import type { BrowserUnusedProgram } from "./runtime-unused-origin";

import { NATIVE_WIDTH_PROGRAM_PATHS } from "./unused-static-closure";

export function nativeWidthProgramMetadata(
  name: string,
  programs: readonly BrowserUnusedProgram[],
) {
  if (!isNativeWidthProgramSet(name, programs)) throw new Error("unknown unused program realm");
  return {
    realm: "Rust native-width test, shared V8 classic-script context",
    projectionOnly: true,
    programOrder:
      "trace before render entrypoint; actual result literal appended after runtime scripts",
    externalProgramsUnmapped: [
      "RuntimeAsset::mermaid materialized bundle",
      "other MermaidRuntimeScripts::build scripts",
    ],
    executionVerified: false,
    artifactVerified: false,
    programs,
  };
}

function isNativeWidthProgramSet(name: string, programs: readonly BrowserUnusedProgram[]) {
  const roles = ["native-test-trace", "native-test-trace", "rust-result-literal"] as const;
  const route = programs[0]?.consumerRoute;
  const routeByPath = new Map(
    route?.map((binding) => [binding.sourcePath, binding.sourceSha256] as const),
  );
  return (
    name === "rust-native-width-test-result" &&
    programs.length === NATIVE_WIDTH_PROGRAM_PATHS.length &&
    !programs.some(
      (program, index) =>
        program.sourcePath !== NATIVE_WIDTH_PROGRAM_PATHS[index] ||
        program.role !== roles[index] ||
        program.mode !== "rust-native-test" ||
        routeByPath.get(program.sourcePath) !== program.sourceSha256 ||
        JSON.stringify(program.consumerRoute) !== JSON.stringify(route),
    ) &&
    routeByPath.size === route?.length
  );
}
