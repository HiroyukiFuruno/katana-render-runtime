import { parseSync, version as swcVersion } from "@swc/core";
import { functionNamed } from "./graph-ast-syntax";
import { astNodes } from "./graph-child-interpreter";
import type {
  ExternalToolBinding,
  ExternalToolRequest,
  SourceCodeContext,
} from "./graph-foundation";
import { object } from "./graph-foundation";
import {
  canonicalNativeUnitAstDigest,
  NATIVE_UNIT_PROGRAM,
  sourceDigest,
} from "./graph-native-unit";
import type { ProcessBinding } from "./graph-shell-process";
import { processMethod } from "./graph-shell-process";

export const DUPLICATION_CLI_FIXTURE = {
  caller: "scripts/quality/duplication-check_test.ts",
  sources: [
    "scripts/quality/duplication-check.ts",
    "scripts/quality/duplication-schema.ts",
    "scripts/quality/owned-source-inventory.ts",
    "scripts/drawio/resource-common.ts",
    "scripts/drawio/resource-image-validation.ts",
  ],
  moduleAstSha256: "197b0836c5dd319b448c01c05b64dabc8474dd97c197f5716f8ef8705692e853",
};

export function duplicationFixtureExecutions(
  module: Record<string, unknown>,
  context: SourceCodeContext | undefined,
): { calls: Map<Record<string, unknown>, string[]>; errors: string[] } {
  const result = new Map<Record<string, unknown>, string[]>();
  if (context?.name !== DUPLICATION_CLI_FIXTURE.caller) return { calls: result, errors: [] };
  if (DUPLICATION_CLI_FIXTURE.sources.some((source) => context.read(source) === undefined))
    return { calls: result, errors: ["!unresolved-executable"] };
  const fixture = functionNamed(module, "withDuplicationCliFixture");
  const runner = functionNamed(module, "runDuplicationCli");
  if (
    !fixture ||
    !runner ||
    canonicalNativeUnitAstDigest(module) !== DUPLICATION_CLI_FIXTURE.moduleAstSha256
  )
    return { calls: result, errors: ["!unresolved-executable"] };
  const calls = astNodes(runner).filter((node) => {
    const callee = object(node.callee);
    return (
      node.type === "CallExpression" &&
      callee?.type === "MemberExpression" &&
      object(callee.object)?.value === "Bun" &&
      object(callee.property)?.value === "spawnSync"
    );
  });
  if (calls.length === 1 && calls[0]) result.set(calls[0], ["!execute-local:duplication-check.ts"]);
  return {
    calls: result,
    errors: result.size === 1 ? [] : ["!unresolved-executable"],
  };
}

export function drawioCandidateExecutions(
  module: Record<string, unknown>,
  source: string,
  context: SourceCodeContext | undefined,
  processes: Map<string, ProcessBinding>,
): Map<Record<string, unknown>, string[]> {
  const result = new Map<Record<string, unknown>, string[]>();
  if (
    context?.name !== "scripts/drawio/candidate-svg-rasterize.ts" ||
    sourceDigest(source) !== "1f5656e1851acaeb54e000943ea2895e5f70873362aa3cedb782f49f07ee86f3"
  )
    return result;
  const entrypoint = "crates/katana-render-runtime-cli/src/main.rs";
  const producer = "crates/katana-render-runtime-cli/src/diagram_cmd.rs";
  const entrypointSource = context.read(entrypoint);
  const producerSource = context.read(producer);
  if (
    entrypointSource === undefined ||
    producerSource === undefined ||
    sourceDigest(entrypointSource) !==
      "2912ee3ce781f3f562d10c3a8988741b0d10c57fa259aee8bb7eae3e9e0c5a17" ||
    sourceDigest(producerSource) !==
      "7ae6af316a170f7a58b1b59f22155e1463d00c6d88b21f5d7b2a461be8ae3caa"
  )
    return result;
  const calls = astNodes(module).filter((node) => {
    if (node.type !== "CallExpression") return false;
    const process = processMethod(object(node.callee), processes);
    return process?.api === "node" && process.method === "spawnSync";
  });
  if (calls.length === 1 && calls[0]) result.set(calls[0], [entrypoint]);
  return result;
}

export function externalToolBindingMatches(
  request: ExternalToolRequest,
  binding: ExternalToolBinding,
): boolean {
  return (
    Object.entries(request).every(([key, value]) => Reflect.get(binding, key) === value) &&
    binding.packageName === "typescript" &&
    binding.packageVersion === "7.1.2" &&
    binding.verification === "observed-local-pins" &&
    binding.artifactVerified === false &&
    binding.inputPins.length > 0 &&
    binding.inputPins.every(
      (pin) => pin.physicalPath.length > 0 && /^[a-f0-9]{64}$/.test(pin.sha256),
    ) &&
    binding.runtime.kind === "bun" &&
    binding.runtime.version === "1.4.5" &&
    binding.runtime.path.length > 0 &&
    /^[a-f0-9]{64}$/.test(binding.runtime.sha256) &&
    binding.lockIdentities.length > 0 &&
    binding.lockIdentities.every(
      (identity) => identity.defaultRegistry && identity.integrity.startsWith("sha512-"),
    )
  );
}

export function nativeUnitProgramVerified(
  module: Record<string, unknown>,
  source: string,
  context: SourceCodeContext,
): boolean {
  if (!reviewedUnitSourceMatches(source, module, NATIVE_UNIT_PROGRAM, "wrapper")) return false;
  const caller = context.importerSource;
  if (
    caller === undefined ||
    caller !== context.read(NATIVE_UNIT_PROGRAM.caller) ||
    !reviewedUnitSourceMatches(caller, undefined, NATIVE_UNIT_PROGRAM, "caller")
  )
    return false;
  return true;
}

export function reviewedUnitSourceMatches(
  source: string,
  module: unknown,
  program: {
    wrapperSourceSha256: string;
    wrapperAstSha256: string;
    callerSourceSha256: string;
    callerAstSha256: string;
    swcVersion: string;
  },
  role: "wrapper" | "caller",
): boolean {
  const expectedSource =
    role === "wrapper" ? program.wrapperSourceSha256 : program.callerSourceSha256;
  const expectedAst = role === "wrapper" ? program.wrapperAstSha256 : program.callerAstSha256;
  if (sourceDigest(source) !== expectedSource || swcVersion !== program.swcVersion) return false;
  try {
    const ast = module ?? parseSync(source, { syntax: "typescript", tsx: true });
    return canonicalNativeUnitAstDigest(ast) === expectedAst;
  } catch {
    return false;
  }
}
