import { parseSync, version as swcVersion } from "@swc/core";
import { importKey, memberOf } from "./graph-ast-syntax";
import { astNodes } from "./graph-child-interpreter";
import { NATIVE_WIDTH_HASH_CALLER } from "./graph-facts-width";
import { externalToolBindingMatches } from "./graph-fixture-executions";
import type { ExternalToolRequest, SourceCodeContext } from "./graph-foundation";
import { literal, object } from "./graph-foundation";
import {
  canonicalNativeUnitAstDigest,
  REVIEWED_SWC_VERSION,
  sourceDigest,
} from "./graph-native-unit";
import {
  bunNamespaceEscaped,
  bunSpyArgument,
  directCallOf,
  globalBunReference,
  isTypeofReference,
  nodeProcessEscaped,
} from "./graph-process-routes";
import type { ProcessBinding } from "./graph-shell-process";
import {
  identifierKey,
  nodeProcessModules,
  processMethod,
  processMethods,
} from "./graph-shell-process";
import { assignedBindings } from "./graph-static-bindings";

export function reviewedBunSpyArguments(module: Record<string, unknown>): Set<object> {
  const spyOn = importKey(module, "bun:test", "spyOn");
  const allowed = new Set<object>();
  if (!spyOn) return allowed;
  const assigned = assignedBindings(module);
  if (assigned.has(spyOn) || assigned.has("Bun:1")) return allowed;
  const nodes = astNodes(module);
  const restores = new Set(
    nodes
      .filter(
        (node) =>
          node.type === "CallExpression" &&
          memberOf(node.callee, identifierKey(object(node.callee)?.object), "mockRestore") &&
          Array.isArray(node.arguments) &&
          node.arguments.length === 0,
      )
      .map((node) => object(object(node.callee)?.object)),
  );
  const declarations = nodes
    .filter((node) => node.type === "VariableDeclaration" && node.kind === "const")
    .flatMap((node) => (Array.isArray(node.declarations) ? node.declarations : []));
  for (const value of declarations) {
    const variable = object(value);
    const candidate = bunSpyArgument(variable, spyOn, assigned);
    if (!candidate) continue;
    const uses = nodes.filter((node) => identifierKey(node) === candidate.key);
    if (uses.length === 2 && uses.every((node) => node === variable?.id || restores.has(node)))
      allowed.add(candidate.target);
  }
  return allowed;
}

export function processApiEscaped(
  node: Record<string, unknown>,
  parent: Record<string, unknown> | undefined,
  grandparent: Record<string, unknown> | undefined,
  processes: Map<string, ProcessBinding>,
): boolean {
  if (bunNamespaceEscaped(node, parent, processes)) return true;
  if (globalBunReference(node)) return !isTypeofReference(node, parent);
  const binding = processes.get(identifierKey(node) ?? "");
  if (binding && (binding.api === "node" || processMethods.includes(binding.method)))
    return nodeProcessEscaped(node, parent, grandparent, binding, processes);
  return bunMemberEscaped(node, parent, processes);
}

export function bunMemberEscaped(
  node: Record<string, unknown>,
  parent: Record<string, unknown> | undefined,
  processes: Map<string, ProcessBinding>,
): boolean {
  if (node.type !== "MemberExpression") return false;
  const method = processMethod(node, processes);
  const key = identifierKey(node.object);
  const namespace = processes.get(key ?? "");
  const computed = object(node.property)?.type === "Computed";
  const bunNamespace = key === "Bun:1" || (namespace?.api === "bun" && namespace.method === "*");
  if (method?.api !== "bun" && !(computed && bunNamespace)) return false;
  return (
    (computed || processMethods.includes(method?.method ?? "")) &&
    !(directCallOf(node, parent) && !computed)
  );
}

export function declarationCode(node: Record<string, unknown>): string[] {
  if (node.type === "TsImportEqualsDeclaration") {
    const reference = object(node.moduleRef);
    if (reference?.type !== "TsExternalModuleReference") return [];
    const name = literal(reference.expression);
    if (!name) return ["!unresolved-import"];
    return !node.isTypeOnly && nodeProcessModules.includes(name)
      ? [name, "!unresolved-executable"]
      : [name];
  }
  if (
    !["ImportDeclaration", "ExportAllDeclaration", "ExportNamedDeclaration"].includes(
      String(node.type),
    )
  )
    return [];
  const name = literal(node.source);
  if (!name) return [];
  return node.type !== "ImportDeclaration" && !node.typeOnly && nodeProcessModules.includes(name)
    ? [name, "!unresolved-executable"]
    : [name];
}

export function bindExternalCall(
  node: Record<string, unknown>,
  toolCall: Record<string, unknown> | undefined,
  module: Record<string, unknown>,
  source: string,
  context: SourceCodeContext | undefined,
): boolean {
  if (node !== toolCall || !context?.resolveExternalTool || !context.onExternalToolBinding)
    return false;
  const request: ExternalToolRequest = {
    kind: "typescript-bootstrap",
    caller: context.name,
    target: "node_modules/typescript/bin/tsc",
    executable: "process.execPath",
    argvClass: "typescript-show-config-safe-project",
    callerSourceSha256: sourceDigest(source),
    callerAstSha256: canonicalNativeUnitAstDigest(module),
    swcVersion,
  };
  try {
    const binding = context.resolveExternalTool(request);
    if (!binding || !externalToolBindingMatches(request, binding)) return false;
    context.onExternalToolBinding(binding);
    return true;
  } catch {
    return false;
  }
}

export const HOST_EVIDENCE_SOURCE_AST_SHA256: Record<string, string | readonly string[]> = {
  "scripts/runtime-bundles/runtime-unused-native-width-hash.ts":
    "87c8d1d68c8b1237f6b0c359a62565df6e6f03bc5c997fef1f684dba776b941f",
  "scripts/runtime-bundles/runtime-rust-facts-host.ts": [
    "2061efe1c89dbba078fba37fbebfd8cb90bfb562b9b312933b02c0e16343f21a",
    "44853e4e8df1cfa6078c1024b409d599f8c0c2e390f563b066cb820c82175988",
  ],
  "scripts/runtime-bundles/runtime-rust-facts-host-inputs.ts": [
    "40df14dfcb4405647185a8816425a6fbd1eb7898d6729e28cc2af72e4ebb85ad",
    "4ae163123adbbd0181db59242638d6d449e71f8b2180a900d3f4e2e8779fae50",
  ],
  "scripts/runtime-bundles/runtime-rust-facts-host-protocol.ts": [
    "344dcff1107ae20df8a5a7aa75403b76980b2975e55eb22d26150ad44a87d238",
    "bbcf3d61a04e5ccebaf7ec759d0e2a78d20e8ee8d097e885f3896083546a4ad6",
  ],
  "scripts/runtime-bundles/runtime-mathjax-audit-evidence.ts":
    "4484139b289df41f69436936caa5a09477a132822f25b9c35dd68282332dadca",
  "scripts/runtime-bundles/runtime-mathjax-audit-evidence-inputs.ts":
    "8e3c0de23f105aa01b239c4a19435d3519b4a06aa729dcad76849d74024e0486",
  "scripts/runtime-bundles/runtime-unused-import-scan.ts":
    "fb40e604fd7b9063f066fd70f5029fec5210eac638a2f74b8777279a4d2c55c8",
  "scripts/runtime-bundles/runtime-mathjax-audit-evidence-producer.ts":
    "7ebce6df5e2534548bc16efb72981e9af2f1f458ac6ec67109c5dccbbe8c05a2",
};

export function hostEvidenceSourceVerified(name: string, source: string): boolean {
  const expected = HOST_EVIDENCE_SOURCE_AST_SHA256[name];
  if (!expected || swcVersion !== REVIEWED_SWC_VERSION) return false;
  try {
    const ast = parseSync(source, { syntax: "typescript", tsx: false });
    const digest = canonicalNativeUnitAstDigest(ast, [], name === NATIVE_WIDTH_HASH_CALLER);
    return typeof expected === "string" ? digest === expected : expected.includes(digest);
  } catch {
    return false;
  }
}
