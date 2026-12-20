import { parseSync } from "@swc/core";
import { unchangedParameter } from "./graph-ast-analysis";
import { callArguments, functionNamed, importKey } from "./graph-ast-syntax";
import { astNodes } from "./graph-child-interpreter";
import { defaultImportBinding } from "./graph-facts-width";
import type { SourceCodeContext } from "./graph-foundation";
import { object } from "./graph-foundation";
import { canonicalNativeUnitAstDigest } from "./graph-native-unit";
import { identifierKey } from "./graph-shell-process";

export function gitInventoryConsumersVerified(
  module: Record<string, unknown>,
  context: SourceCodeContext,
): boolean {
  const local = functionNamed(module, "assertCurrentGitSourceSet");
  const nativeCalls = astNodes(module).filter((node) =>
    callArguments(node, identifierKey(local?.identifier)),
  );
  if (
    canonicalNativeUnitAstDigest(nativeCalls) !==
    "f6d7d84c736c6c7ccbfc2e4aa62fbb24b6853cb115684babb510a35925f3857a"
  )
    return false;
  const source = context.read("scripts/mermaid/native-cli-managed-inputs.ts");
  if (!source) return false;
  const managed = parseSync(source, { syntax: "typescript", tsx: true }) as unknown as Record<
    string,
    unknown
  >;
  const key = importKey(managed, "./native-build-receipt", "assertCurrentGitSourceSet");
  const managedCalls = astNodes(managed).filter((node) => callArguments(node, key));
  return (
    canonicalNativeUnitAstDigest(managedCalls) ===
    "8802f95529c87305942d1b71c4d18604a69cd00f435b5325557dea898902f3ab"
  );
}

export function gitSourceInventoryCalls(
  module: Record<string, unknown>,
  context: SourceCodeContext | undefined,
): Set<Record<string, unknown>> {
  const result = new Set<Record<string, unknown>>();
  if (context?.name !== "scripts/mermaid/native-build-receipt.ts") return result;
  const inventory = functionNamed(module, "assertCurrentGitSourceSet");
  if (
    !inventory ||
    canonicalNativeUnitAstDigest(inventory, [], true) !==
      "6c498325892b2a74804f821349c5f2628c4df7bfcdbe95e63a24af6cc87040ba" ||
    !gitInventoryConsumersVerified(module, context)
  )
    return result;
  const exec = importKey(module, "node:child_process", "execFileSync");
  for (const node of astNodes(inventory)) if (callArguments(node, exec)) result.add(node);
  return result;
}

export function reviewedFixtureVariables(
  nodes: readonly Record<string, unknown>[],
  units: Readonly<Record<string, string>>,
): Record<string, unknown>[] | undefined {
  const selected: Record<string, unknown>[] = [];
  for (const [name, digest] of Object.entries(units)) {
    const declarations = nodes.filter(
      (node) => node.type === "VariableDeclarator" && object(node.id)?.value === name,
    );
    const declaration = declarations[0];
    if (
      declarations.length !== 1 ||
      !declaration ||
      canonicalNativeUnitAstDigest(declaration, [], true) !== digest
    )
      return undefined;
    selected.push(declaration);
  }
  return selected;
}

export function semanticFixtureImports(
  module: Record<string, unknown>,
  context: SourceCodeContext | undefined,
): Map<Record<string, unknown>, string[]> {
  const result = new Map<Record<string, unknown>, string[]>();
  const realm = "scripts/runtime-bundles/runtime-unused-semantic-adapter_test_realm-cases.ts";
  if (
    !context ||
    (context.name !== realm &&
      context.name !== "scripts/runtime-bundles/runtime-unused-semantic-adapter_test_actual.ts")
  )
    return result;
  const units = {
    physicalOwnerFixture: "41a421c765d72a5c35bcfc563ae27d1e2abd9f1dcbad53ff0fbae12595e16626",
    actualPhysicalFactory: "c0a4404adce42c06263c954f434b64834ab03e3d2ba088b6adae40975323011a",
  };
  const nodes = astNodes(module),
    fs = defaultImportBinding(module, "node:fs"),
    paths = defaultImportBinding(module, "node:path");
  if (
    !fs ||
    !paths ||
    !unchangedParameter(module, fs.key) ||
    !unchangedParameter(module, paths.key)
  )
    return result;
  if (context.name === realm) return reviewedRealmImports(nodes);
  const selected = reviewedFixtureVariables(nodes, units);
  if (!selected) return result;
  if (
    selected
      .flatMap(astNodes)
      .some(
        (node) =>
          node.type === "Identifier" &&
          ((node.value === "fs" && identifierKey(node) !== fs.key) ||
            (node.value === "path" && identifierKey(node) !== paths.key)),
      )
  )
    return result;
  const catalog = context.read("scripts/runtime-bundles/runtime-unused-entrypoint-owner.ts");
  const catalogModule = catalog ? parseSync(catalog, { syntax: "typescript" }) : undefined;
  const declarations = astNodes(catalogModule).filter(
    (node) =>
      node.type === "VariableDeclarator" &&
      ["base", "entrypointOwnerPaths"].includes(String(object(node.id)?.value)),
  );
  const entrypoint = importKey(module, "./runtime-unused-entrypoint-owner", "entrypointOwnerPaths");
  if (
    entrypoint &&
    declarations.length === 2 &&
    canonicalNativeUnitAstDigest(declarations) ===
      "ea538f6fbbd72c277c6eae304096fbb524f6516fc8fa6744b4d164b0fcfeeb3c" &&
    unchangedParameter(module, entrypoint)
  ) {
    const calls = astNodes(selected[1]).filter(
      (node) => node.type === "CallExpression" && object(node.callee)?.type === "Import",
    );
    if (calls.length === 1 && calls[0])
      result.set(calls[0], [
        "crates/katana-render-runtime/src/markdown/diagram_runtime/source/mermaid/runtime_definition.ts",
      ]);
  }
  return result;
}

function reviewedRealmImports(nodes: readonly Record<string, unknown>[]) {
  const result = new Map<Record<string, unknown>, string[]>();
  // この二つはSDK偽装を拒否する実JS反例であり、生成内容にも追加のimport/実行を許可しない。
  const loops = nodes.filter(
    (node) =>
      node.type === "ForOfStatement" &&
      canonicalNativeUnitAstDigest(node) ===
        "852e87695c6a51a99b3699644912258fe958636c800edabd56b0f1037bdcb282",
  );
  if (loops.length === 1) {
    const calls = astNodes(loops[0]).filter(
      (node) => node.type === "CallExpression" && object(node.callee)?.type === "Import",
    );
    if (calls.length === 1 && calls[0]) result.set(calls[0], []);
  }
  return result;
}
