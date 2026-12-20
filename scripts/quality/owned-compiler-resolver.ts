import fs from "node:fs";
import type {
  ExternalToolBinding,
  ExternalToolRequest,
  ExternalToolResolver,
} from "../html/harness-contract-graph";
import {
  type CompilerPin,
  compilerInputPins,
  compilerLockIdentities,
  compilerPackageIdentity,
  compilerRoot,
  compilerRuntime,
  fileSha256,
  reviewedCompilerFiles,
  verifyCompilerInputs,
} from "./owned-compiler-input";
import { safeFile } from "./owned-compiler-path";

function compilerRequestMatches(root: string, request: ExternalToolRequest): boolean {
  return (
    request.kind === "typescript-bootstrap" &&
    request.caller === "scripts/quality/owned-type-projects.ts" &&
    request.target === "node_modules/typescript/bin/tsc" &&
    request.executable === "process.execPath" &&
    request.argvClass === "typescript-show-config-safe-project" &&
    fs.realpathSync(root) === compilerRoot
  );
}

function compilerToolSnapshot(root: string, request: ExternalToolRequest): ExternalToolBinding {
  const inputPins = compilerInputPins();
  for (const input of inputPins)
    if (reviewedCompilerFiles[input.name] && reviewedCompilerFiles[input.name] !== input.sha256)
      throw new Error(`unreviewed TypeScript compiler input: ${input.name}`);
  for (const name of ["package.json", "bun.lock", request.caller]) {
    const physicalPath = safeFile(root, name);
    inputPins.push({ name, physicalPath, sha256: fileSha256(physicalPath) });
  }
  compilerPackageIdentity();
  const lockIdentities = compilerLockIdentities(root);
  return {
    ...request,
    packageName: "typescript",
    packageVersion: "7.1.2",
    verification: "observed-local-pins",
    artifactVerified: false,
    inputPins,
    runtime: compilerRuntime(),
    lockIdentities,
  };
}

function verifiedCompilerCallerPath(
  root: string,
  snapshot: ExternalToolBinding,
  request: ExternalToolRequest,
): string | undefined {
  if (
    request.callerSourceSha256 !== snapshot.callerSourceSha256 ||
    request.callerAstSha256 !== snapshot.callerAstSha256 ||
    request.swcVersion !== snapshot.swcVersion
  )
    return undefined;
  const physicalPath = safeFile(root, request.caller);
  return fileSha256(physicalPath) === request.callerSourceSha256 ? physicalPath : undefined;
}

function copyCompilerBinding(
  binding: ExternalToolBinding,
  inputPins: readonly CompilerPin[] = binding.inputPins,
): ExternalToolBinding {
  return {
    ...binding,
    inputPins: inputPins.map((pin) => ({ ...pin })),
    runtime: { ...binding.runtime },
    lockIdentities: binding.lockIdentities.map((identity) => ({ ...identity })),
  };
}

export function typeScriptToolBinding(root: string): ExternalToolResolver {
  let snapshot: ExternalToolBinding | undefined;
  return (request) => {
    if (!compilerRequestMatches(root, request)) return undefined;
    snapshot ??= compilerToolSnapshot(root, request);
    verifyCompilerInputs(snapshot.inputPins);
    const runtime = compilerRuntime();
    if (JSON.stringify(runtime) !== JSON.stringify(snapshot.runtime))
      throw new Error("TypeScript Bun runtime changed");
    return verifiedCompilerCallerPath(root, snapshot, request)
      ? copyCompilerBinding(snapshot)
      : undefined;
  };
}

export interface TypeScriptToolInspectionScope {
  resolve: ExternalToolResolver;
  verify: () => void;
}

export function typeScriptToolInspectionScope(root: string): TypeScriptToolInspectionScope {
  let snapshot: ExternalToolBinding | undefined;
  const observedPins = new Map<string, CompilerPin>();
  let startVerified = false;
  let observedRuntime: ExternalToolBinding["runtime"] | undefined;

  const resolve: ExternalToolResolver = (request) => {
    if (!compilerRequestMatches(root, request)) return undefined;
    snapshot ??= compilerToolSnapshot(root, request);
    const current = snapshot;
    if (!startVerified) {
      // 初回取得と終端照合へ束縛し、同じinspection内の重複hashを避ける。
      observedRuntime = current.runtime;
      startVerified = true;
    }
    const physicalPath = verifiedCompilerCallerPath(root, current, request);
    if (!physicalPath) return undefined;
    observedPins.set(request.caller, {
      name: request.caller,
      physicalPath,
      sha256: request.callerSourceSha256,
    });
    const inputPins = [...current.inputPins, ...observedPins.values()].filter(
      (pin, index, pins) => pins.findIndex((candidate) => candidate.name === pin.name) === index,
    );
    // WHY: 呼出し側のbinding改変でinspection終端のpin検証状態を汚染させない。
    return copyCompilerBinding(current, inputPins);
  };

  return {
    resolve,
    verify: () => {
      if (!snapshot || !startVerified || !observedRuntime) return;
      verifyCompilerInputs([...snapshot.inputPins, ...observedPins.values()]);
      const runtime = compilerRuntime();
      if (JSON.stringify(runtime) !== JSON.stringify(observedRuntime))
        throw new Error("TypeScript Bun runtime changed during inspection");
    },
  };
}
