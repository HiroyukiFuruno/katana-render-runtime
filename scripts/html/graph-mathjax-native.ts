import { parseSync } from "@swc/core";
import { astNodes } from "./graph-ast-nodes";
import { functionNamed } from "./graph-ast-syntax";
import { importKey } from "./graph-ast-syntax-helpers";
import { factsDeclarationsVerified } from "./graph-classic-facts";
import { MATHJAX_FACTS_AST, MATHJAX_FACTS_CALLER } from "./graph-classic-mathjax-facts";
import { defaultImportBinding } from "./graph-facts-policy";
import { guardedFactsRecipeVerified } from "./graph-facts-width";
import {
  bunSpawnSyncCall,
  identifierUsesAre,
  memberCallArguments,
  namedCallInitializer,
} from "./graph-facts-width-analysis";
import { identifierKey, object, type SourceCodeContext } from "./graph-foundation";
import { FACTS_CARGO_GUARD_SOURCE } from "./graph-runtime-assets";

export function factsPathBindingVerified(module: Record<string, unknown>): boolean {
  const binding = defaultImportBinding(module, "node:path");
  if (!binding) return false;
  const nodes = astNodes(module);
  const calls = nodes.filter((node) => node.type === "CallExpression");
  const members = nodes.filter(
    (node) => node.type === "MemberExpression" && identifierKey(node.object) === binding.key,
  );
  const allowed = members.filter((member) => {
    const property = object(member.property);
    if (property?.type !== "Identifier") return false;
    if (property.value === "sep") return true;
    if (["posix", "win32"].includes(String(property.value)))
      return calls.some(
        (call) =>
          object(object(call.callee)?.object) === member &&
          ["isAbsolute", "normalize"].includes(
            String(object(object(call.callee)?.property)?.value),
          ),
      );
    return (
      ["resolve", "join", "relative", "isAbsolute"].includes(String(property.value)) &&
      calls.some((call) => call.callee === member)
    );
  });
  const writes = nodes.some(
    (node) =>
      ["AssignmentExpression", "UpdateExpression"].includes(String(node.type)) &&
      astNodes(node.type === "AssignmentExpression" ? node.left : node.argument).some(
        (target) => identifierKey(target) === binding.key,
      ),
  );
  return (
    !writes &&
    allowed.length === members.length &&
    identifierUsesAre(module, binding.key, [
      binding.local,
      ...allowed
        .map((member) => object(member.object))
        .filter((node): node is Record<string, unknown> => node !== undefined),
    ])
  );
}

function safeFsUses(module: Record<string, unknown>): boolean {
  const fs = defaultImportBinding(module, "node:fs");
  if (!fs) return false;
  const fsCalls = astNodes(module)
    .flatMap((node) => {
      const callee = object(node.callee);
      return ["realpathSync", "lstatSync", "readFileSync"].some((method) =>
        memberCallArguments(node, fs.key, method),
      )
        ? [object(callee?.object)]
        : [];
    })
    .filter((node): node is Record<string, unknown> => node !== undefined);
  return identifierUsesAre(module, fs.key, [fs.local, ...fsCalls]);
}

function noGlobalMutation(module: Record<string, unknown>): boolean {
  if (
    astNodes(module).some(
      (node) =>
        node.type === "Identifier" &&
        identifierKey(node) === `${String(node.value)}:1` &&
        ["Reflect", "globalThis", "global", "window", "self"].includes(String(node.value)),
    )
  )
    return false;
  return true;
}

const sourceFiles = "scripts/runtime-bundles/mathjax-source-files.ts";
const auditFile = "scripts/runtime-bundles/mathjax-owned-diagnostics.ts";

// 既存の13宣言を移動先まで照合する。回帰用の読み取り口だけを別途固定する。
function mathjaxDeclarationsVerified(
  module: Record<string, unknown>,
  context: SourceCodeContext,
): boolean {
  const { safeRelative, readSource, readMathJaxOwnedAuditEvidence, ...consumer } =
    MATHJAX_FACTS_AST;
  const source = context.read(sourceFiles);
  const diagnostics = context.read(auditFile);
  if (!source || !diagnostics) return false;
  const files = parseSync(source, { syntax: "typescript" }) as unknown as Record<string, unknown>;
  const audit = parseSync(diagnostics, { syntax: "typescript" }) as unknown as Record<
    string,
    unknown
  >;
  return (
    factsDeclarationsVerified(module, {
      ...consumer,
      readSource: "eeeee72486a75ac2c1d7b4448fd7e01e54eb7432afe6256e9750dee70fba2de5",
    }) &&
    factsDeclarationsVerified(files, { safeRelative, readSource }) &&
    factsDeclarationsVerified(audit, { readMathJaxOwnedAuditEvidence }) &&
    factsPathBindingVerified(files) &&
    factsPathBindingVerified(audit) &&
    safeFsUses(files) &&
    [module, files, audit].every(noGlobalMutation) &&
    [files, audit].every((part) => identifierUsesAre(part, "Bun:1", [])) &&
    !!importKey(files, "./runtime-unused-origin", "physicalUnusedSource") &&
    importKey(module, "./mathjax-source-files", "readSource") === "readPhysicalSource:2" &&
    importKey(module, "./pre-split-rust", "preSplitRust") === "preSplitRust:2" &&
    importKey(audit, "./mathjax-source-files", "readSource") === "readSource:2"
  );
}

export function mathjaxFactsCall(
  module: Record<string, unknown>,
  context: SourceCodeContext | undefined,
): Record<string, unknown> | undefined {
  if (
    context?.name !== MATHJAX_FACTS_CALLER ||
    !mathjaxDeclarationsVerified(module, context) ||
    !factsPathBindingVerified(module)
  )
    return undefined;
  const justfile = context.read("Justfile");
  if (
    !justfile ||
    !guardedFactsRecipeVerified(justfile, "mathjax-consumer-facts") ||
    context.read(FACTS_CARGO_GUARD_SOURCE) === undefined
  )
    return undefined;
  const fn = functionNamed(module, "inspectMathJaxRustFacts");
  if (!fn) return undefined;
  const fs = defaultImportBinding(module, "node:fs");
  const repository = namedCallInitializer(fn, "repositoryRoot", fs?.key, "realpathSync");
  const child = namedCallInitializer(fn, "child", "Bun:1", "spawnSync");
  const calls = astNodes(module).filter(bunSpawnSyncCall);
  if (
    !fs ||
    !repository ||
    !child ||
    repository.index !== 0 ||
    child.index !== 1 ||
    calls.length !== 1 ||
    calls[0] !== child.call ||
    !identifierUsesAre(module, "Bun:1", [child.memberObject])
  )
    return undefined;
  if (
    !safeFsUses(module) ||
    !importKey(module, "./runtime-unused-origin", "physicalUnusedSource") ||
    !importKey(module, "./runtime-unused-source-map", "Lines") ||
    !importKey(module, "zod", "z")
  )
    return undefined;
  return child.call;
}

export const HTML_NATIVE_MEMBER = "crates/katana-render-runtime";

export const HTML_NATIVE_MANIFEST = `${HTML_NATIVE_MEMBER}/Cargo.toml`;
