import { astNodes } from "./graph-child-interpreter";
import { assignmentTarget, object, staticString } from "./graph-foundation";
import { importDirectoryJoin } from "./graph-rtk-process";
import { identifierKey, nodePathBindings } from "./graph-shell-process";

export function assignedBindings(module: Record<string, unknown>): Set<string> {
  return new Set(
    astNodes(module).flatMap((node) =>
      astNodes(assignmentTarget(node)).flatMap((target) => {
        const key = identifierKey(target);
        return key ? [key] : [];
      }),
    ),
  );
}

export interface StaticStringCandidate {
  key: string;
  kind: string;
  value?: string;
  importPath?: string;
  block?: object;
  end?: number;
}

export interface StaticStringBinding {
  value?: string;
  importPath?: string;
  block: object;
  end: number;
}

export interface ResolvedStaticBindings {
  strings: Map<string, string>;
  importPaths: Map<string, string>;
}

export function executionBlocks(module: Record<string, unknown>): WeakMap<object, object> {
  const blocks = new WeakMap<object, object>();
  const visit = (value: unknown, inherited: object): void => {
    if (Array.isArray(value)) {
      for (const child of value) visit(child, inherited);
      return;
    }
    const node = object(value);
    if (!node) return;
    // SWCのmethod.functionも境界に含め、default parameterから外側constを解決しない。
    const boundary =
      [
        "Module",
        "Script",
        "BlockStatement",
        "FunctionDeclaration",
        "FunctionExpression",
        "ArrowFunctionExpression",
        "ClassDeclaration",
        "ClassExpression",
        "GetterProperty",
        "SetterProperty",
        "TsModuleBlock",
        "SwitchCase",
        "ForStatement",
        "ForInStatement",
        "ForOfStatement",
        "CatchClause",
      ].includes(String(node.type)) ||
      (Array.isArray(node.params) && "body" in node);
    const block = boundary ? node : inherited;
    blocks.set(node, block);
    for (const child of Object.values(node)) visit(child, block);
  };
  visit(module, module);
  return blocks;
}

export function callStaticBindings(
  call: Record<string, unknown>,
  bindings: Map<string, StaticStringBinding>,
  blocks: WeakMap<object, object>,
): ResolvedStaticBindings {
  const result: ResolvedStaticBindings = { strings: new Map(), importPaths: new Map() };
  const start = object(call.span)?.start;
  for (const [key, binding] of bindings) {
    if (typeof start !== "number" || binding.block !== blocks.get(call) || binding.end >= start)
      continue;
    if (binding.value !== undefined) result.strings.set(key, binding.value);
    if (binding.importPath !== undefined) result.importPaths.set(key, binding.importPath);
  }
  return result;
}

export function staticStringCandidate(
  node: Record<string, unknown>,
  value: unknown,
  blocks: WeakMap<object, object>,
  paths: Set<string>,
): StaticStringCandidate[] {
  const declaration = object(value);
  const key = identifierKey(declaration?.id);
  if (!key) return [];
  const candidate: StaticStringCandidate = { key, kind: String(node.kind) };
  const block = declaration && blocks.get(declaration);
  const end = object(declaration?.span)?.end;
  if (block) candidate.block = block;
  if (typeof end === "number" && Number.isFinite(end)) candidate.end = end;
  const staticValue = staticString(declaration?.init, new Map());
  if (staticValue !== undefined) candidate.value = staticValue;
  const importPath = importDirectoryJoin(declaration?.init, paths);
  if (importPath !== undefined) candidate.importPath = importPath;
  return [candidate];
}

export function staticStringCandidates(
  module: Record<string, unknown>,
  blocks: WeakMap<object, object>,
  paths: Set<string>,
): StaticStringCandidate[] {
  return astNodes(module).flatMap((node) => {
    if (node.type !== "VariableDeclaration") return [];
    const declarations = Array.isArray(node.declarations) ? node.declarations : [];
    return declarations.flatMap((value) => staticStringCandidate(node, value, blocks, paths));
  });
}

export function staticConstStringBindings(
  module: Record<string, unknown>,
  blocks: WeakMap<object, object>,
): Map<string, StaticStringBinding> {
  const assigned = assignedBindings(module);
  const paths = new Set([...nodePathBindings(module)].filter((key) => !assigned.has(key)));
  const candidates = new Map<string, { count: number; candidate: StaticStringCandidate }>();
  for (const candidate of staticStringCandidates(module, blocks, paths)) {
    candidates.set(candidate.key, {
      count: (candidates.get(candidate.key)?.count ?? 0) + 1,
      candidate,
    });
  }
  return new Map(
    [...candidates].flatMap(([key, { count, candidate }]) =>
      count === 1 &&
      candidate.kind === "const" &&
      (candidate.value !== undefined || candidate.importPath !== undefined) &&
      candidate.block !== undefined &&
      candidate.end !== undefined &&
      !assigned.has(key)
        ? [
            [
              key,
              {
                ...(candidate.value !== undefined ? { value: candidate.value } : {}),
                ...(candidate.importPath !== undefined ? { importPath: candidate.importPath } : {}),
                block: candidate.block,
                end: candidate.end,
              },
            ],
          ]
        : [],
    ),
  );
}

export const SHELL_WORD_PATTERN = /"[^"\n]*"|'[^'\n]*'|[^\s;|&<>]+/g;
