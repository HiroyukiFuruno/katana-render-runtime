import { parseSync } from "@swc/core";
import { unchangedParameter } from "./graph-ast-analysis";
import { functionNamed, importKey, memberOf, parameterKey } from "./graph-ast-syntax";
import { astNodes } from "./graph-child-interpreter";
import { nativeUnitProgramVerified, reviewedUnitSourceMatches } from "./graph-fixture-executions";
import type { SourceCodeContext } from "./graph-foundation";
import {
  NATIVE_BATCH_UNIT_CALLER,
  NATIVE_UNIT_PROGRAM,
  RUNTIME_ASSET_COMPRESSOR_UNIT_PROGRAM,
  sourceDigest,
} from "./graph-native-unit";
import {
  runtimeAssetCompressorArgvVectors,
  runtimeAssetCompressorLaunchShape,
} from "./graph-runtime-assets";
import { identifierKey } from "./graph-shell-process";

export function nativeUnitRoute(
  module: Record<string, unknown>,
  source: string,
  context: SourceCodeContext,
): string | undefined {
  if (
    context.name !== NATIVE_UNIT_PROGRAM.wrapper ||
    context.importer !== NATIVE_UNIT_PROGRAM.caller ||
    !nativeUnitProgramVerified(module, source, context)
  )
    return undefined;
  const binary = parameterKey(functionNamed(module, "spawnNativeCli"), 0);
  if (!binary) return undefined;
  context.onUnitBinding?.({
    ...NATIVE_UNIT_PROGRAM,
    proofKind: "reviewed-canonical-unit-source",
    artifactVerified: false,
    executions: [
      { kind: "unit-self-runtime-version", executable: "process.execPath", argv: ["--version"] },
      {
        kind: "unit-known-absent-temp-path",
        executable: "streamFixture().missingBinary",
        argv: [[], ["--version"]],
      },
      {
        kind: "unit-self-runtime-temp-environment",
        executable: "process.execPath",
        argv: ["-e", "childProgram"],
        temporaryDirectory: "tempRoots.entries().tempRoot",
      },
    ],
  });
  return binary;
}

export function nativeBatchUnitRoute(
  module: Record<string, unknown>,
  source: string,
  context: SourceCodeContext,
): string | undefined {
  if (
    context.name !== NATIVE_UNIT_PROGRAM.wrapper ||
    context.importer !== NATIVE_BATCH_UNIT_CALLER.path ||
    !reviewedUnitSourceMatches(source, module, NATIVE_UNIT_PROGRAM, "wrapper")
  )
    return undefined;
  const caller = context.importerSource;
  if (
    caller === undefined ||
    caller !== context.read(NATIVE_BATCH_UNIT_CALLER.path) ||
    sourceDigest(caller) !== NATIVE_BATCH_UNIT_CALLER.sourceSha256
  )
    return undefined;
  let callerModule: Record<string, unknown>;
  try {
    callerModule = parseSync(caller, { syntax: "typescript", tsx: true }) as unknown as Record<
      string,
      unknown
    >;
  } catch {
    return undefined;
  }
  const spawn = importKey(callerModule, "./native-cli-process", "spawnNativeCli");
  const batch = importKey(callerModule, "./native-render-batch", "renderNativeFixtureBatch");
  const child = functionNamed(callerModule, "runChild");
  const childCalls = astNodes(child).filter(
    (node) => node.type === "CallExpression" && identifierKey(node.callee) === spawn,
  );
  const batchCalls = astNodes(callerModule).filter(
    (node) => node.type === "CallExpression" && identifierKey(node.callee) === batch,
  );
  const wrapper = functionNamed(module, "spawnNativeCli");
  const binary = parameterKey(wrapper, 0);
  return spawn && batch && child && childCalls.length === 1 && batchCalls.length === 3 && binary
    ? unchangedParameter(wrapper, binary)
      ? binary
      : undefined
    : undefined;
}

export function runtimeAssetCompressorUnitCall(
  module: Record<string, unknown>,
  source: string,
  context: SourceCodeContext | undefined,
): Record<string, unknown> | undefined {
  const program = RUNTIME_ASSET_COMPRESSOR_UNIT_PROGRAM;
  if (
    context?.name !== program.caller ||
    context.importer !== undefined ||
    !reviewedUnitSourceMatches(source, module, program, "caller")
  )
    return undefined;
  const wrapper = context.read(program.wrapper);
  const calls = astNodes(module).filter(
    (node) => node.type === "CallExpression" && memberOf(node.callee, "Bun:1", "spawn"),
  );
  const runner = functionNamed(module, "runCompressorCli");
  if (
    wrapper === undefined ||
    !reviewedUnitSourceMatches(wrapper, undefined, program, "wrapper") ||
    calls.length !== 1 ||
    !runner ||
    !runtimeAssetCompressorLaunchShape(module, calls[0], runner) ||
    !runtimeAssetCompressorArgvVectors(module)
  )
    return undefined;
  context.onUnitBinding?.({
    proofKind: "reviewed-canonical-unit-source",
    artifactVerified: false,
    caller: program.caller,
    callerSourceSha256: program.callerSourceSha256,
    callerAstSha256: program.callerAstSha256,
    wrapper: program.wrapper,
    wrapperSourceSha256: program.wrapperSourceSha256,
    wrapperAstSha256: program.wrapperAstSha256,
    swcVersion: program.swcVersion,
    executions: [
      {
        kind: "unit-runtime-asset-compressor-cli",
        executable: "process.execPath",
        script: "scripts/runtime-assets/runtime-package-asset-compressor.ts",
        argv: [
          ["--write", "--zenuml-only"],
          ["--zenuml-only", "--check"],
          ["--check", "--zenuml-only"],
        ],
        cwd: "temporaryRoot()",
        stdio: { stdout: "pipe", stderr: "pipe" },
      },
    ],
  });
  return calls[0];
}
