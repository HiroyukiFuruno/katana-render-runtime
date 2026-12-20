import path from "node:path";
import { parseSync } from "@swc/core";
import type { ContractContext } from "./owned-context";
import { discoverableBunTest } from "./owned-javascript";
import { sideEffectTests } from "./registered-test-loops";

const roots = [
  "scripts/html/harness-contract_test.ts",
  "scripts/quality/owned-validation-contract_test.ts",
  "scripts/runtime-bundles/runtime-unused-semantic-adapter_test.ts",
  "scripts/runtime-bundles/runtime-unused-check_test.ts",
];

type Source = Pick<ContractContext, "read" | "tracked" | "visible">;
type Body = ReturnType<typeof parseSync>["body"];
type Statement = Body[number];

function imported(node: Statement, module: string, symbol: string): boolean {
  return (
    node.type === "ImportDeclaration" &&
    !node.typeOnly &&
    node.source.value === module &&
    node.specifiers.some(
      (specifier) =>
        specifier.type === "ImportSpecifier" &&
        !specifier.isTypeOnly &&
        specifier.local.value === symbol &&
        (!specifier.imported || specifier.imported.value === symbol),
    )
  );
}

function called(body: Body, describe: boolean): Set<string> {
  const calls = new Set<string>();
  for (const statement of body) {
    if (statement.type !== "ExpressionStatement" || statement.expression.type !== "CallExpression")
      continue;
    const { callee, arguments: args } = statement.expression;
    if (callee.type !== "Identifier") continue;
    if (args.length === 0) calls.add(callee.value);
    const fn = args[1]?.expression;
    if (
      describe &&
      callee.value === "describe" &&
      args.length === 2 &&
      fn?.type === "ArrowFunctionExpression" &&
      !fn.async &&
      fn.params.length === 0 &&
      "stmts" in fn.body &&
      ["BlockStatement", "FunctionBody"].includes(fn.body.type) &&
      fn.body.stmts.every((s) => s.type === "ExpressionStatement")
    ) {
      for (const name of called(fn.body.stmts, false)) calls.add(name);
    }
  }
  return calls;
}

function moduleName(owner: string, source: string): string | undefined {
  if (!/^\.\/[A-Za-z0-9_-]+$/.test(source)) return undefined;
  return path.posix.join(path.posix.dirname(owner), `${source}.ts`);
}

const bodies = new WeakMap<Source, Map<string, Body>>();
function parse(ctx: Source, name: string): Body | undefined {
  if (!ctx.tracked.has(name) || !ctx.visible.has(name)) return;
  let cache = bodies.get(ctx);
  if (!cache) {
    cache = new Map();
    bodies.set(ctx, cache);
  }
  const result = cache.get(name) ?? parseSync(ctx.read(name), { syntax: "typescript" }).body;
  cache.set(name, result);
  return result;
}

function testBody(body: Body): boolean {
  return body.some(
    (node) =>
      node.type === "ImportDeclaration" &&
      node.source.value === "bun:test" &&
      !node.typeOnly &&
      node.specifiers.some(
        (s) =>
          s.type === "ImportSpecifier" &&
          !s.isTypeOnly &&
          ["it", "describe", "test"].includes(s.imported?.value ?? s.local.value),
      ),
  );
}

// 直接 import する補助モジュールを対象とする。テスト本体は登録関数を別途検証する。
function helpers(ctx: Source, source: string, body: Body): string[] {
  const result: string[] = [];
  for (const node of body) {
    if (
      node.type !== "ImportDeclaration" ||
      node.typeOnly ||
      (node.specifiers.length > 0 &&
        node.specifiers.every((s) => s.type === "ImportSpecifier" && s.isTypeOnly))
    )
      continue;
    const name = moduleName(source, node.source.value);
    if (!name || !ctx.tracked.has(name) || !ctx.visible.has(name)) continue;
    const child = parse(ctx, name);
    if (
      child &&
      !testBody(child) &&
      child.some((n) => n.type === "ImportDeclaration" && n.source.value === "bun:test")
    )
      result.push(name);
  }
  return result;
}

function registeredImport(
  node: Extract<Statement, { type: "ImportDeclaration" }>,
  child: Body,
  calls: Set<string>,
): boolean {
  return node.specifiers.length === 0
    ? child.some((n) => imported(n, "bun:test", "test")) && sideEffectTests(child)
    : child.some(
        (s) =>
          s.type === "ExportDeclaration" &&
          s.declaration.type === "FunctionDeclaration" &&
          !s.declaration.async &&
          !s.declaration.generator &&
          s.declaration.params.length === 0 &&
          calls.has(s.declaration.identifier.value) &&
          imported(node, node.source.value, s.declaration.identifier.value),
      );
}

export function registeredModules(ctx: Source, entry: string): Set<string> {
  const result = new Set<string>();
  const body = parse(ctx, entry);
  if (!body) return result;
  const calls = called(
    body,
    body.some((n) => imported(n, "bun:test", "describe")),
  );
  for (const node of body) {
    if (node.type !== "ImportDeclaration" || node.typeOnly) continue;
    const name = moduleName(entry, node.source.value);
    if (!name) continue;
    const child = parse(ctx, name);
    if (!child) continue;
    const active = registeredImport(node, child, calls);
    if (!active) continue;
    result.add(name);
    for (const helper of helpers(ctx, name, child)) result.add(helper);
  }
  return result;
}

const registrations = new WeakMap<Source, Map<string, string>>();
export function bunTestEntry(ctx: Source, name: string): string {
  if (discoverableBunTest(name)) return name;
  let owners = registrations.get(ctx);
  if (!owners) {
    owners = new Map();
    for (const root of roots)
      for (const child of registeredModules(ctx, root)) owners.set(child, root);
    registrations.set(ctx, owners);
  }
  return owners.get(name) ?? name;
}
