import { parseSync } from "@swc/core";
import { unchangedParameter } from "./graph-ast-analysis";
import { functionNamed, importKey } from "./graph-ast-syntax";
import { astNodes } from "./graph-child-interpreter";
import type { SourceCodeContext } from "./graph-foundation";
import { object } from "./graph-foundation";
import { identifierKey } from "./graph-shell-process";

type Syntax = Record<string, unknown>;

function readCompilerModule(context: SourceCodeContext, name: string) {
  const source = context.read(`scripts/quality/owned-compiler-${name}.ts`);
  return source ? object(parseSync(source, { syntax: "typescript", tsx: true })) : undefined;
}

function verifiedFunction(owner: Syntax, name: string) {
  const fn = functionNamed(owner, name);
  if (!fn) return undefined;
  const key = identifierKey(fn.identifier);
  const declarations = astNodes(owner).filter(
    (node) => node.type === "FunctionDeclaration" && identifierKey(node.identifier) === key,
  );
  return declarations.length === 1 && unchangedParameter(owner, key) ? fn : undefined;
}

function importsFunction(owner: Syntax, source: string, name: string) {
  const key = importKey(owner, source, name);
  return key?.startsWith(`${name}:`) && unchangedParameter(owner, key);
}

export function compilerFunctions(module: Syntax, context: SourceCodeContext) {
  const paths = readCompilerModule(context, "path");
  const input = readCompilerModule(context, "input");
  const resolver = readCompilerModule(context, "resolver");
  if (!paths || !input || !resolver) return undefined;
  if (
    !importsFunction(module, "./owned-compiler-path", "safeFile") ||
    !importsFunction(resolver, "./owned-compiler-input", "compilerRuntime")
  )
    return undefined;
  // 分割前の4関数と同じ順序で本体を照合し、別モジュールの同名関数は受理しない。
  return [
    verifiedFunction(paths, "safeRelative"),
    verifiedFunction(paths, "safeFile"),
    verifiedFunction(module, "queryTypeProject"),
    verifiedFunction(input, "compilerRuntime"),
  ];
}
