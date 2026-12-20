import type { SourceSyntaxNode } from "./graph-child-interpreter";
import {
  astNodes,
  sourceSyntaxNodes,
  sourceSyntaxTypes,
  visitAstChildren,
} from "./graph-child-interpreter";
import { literal, object } from "./graph-foundation";
import { declarationCode } from "./graph-process-escapes";
import { identifierKey } from "./graph-shell-process";

export function sourceSyntax(module: Record<string, unknown>): readonly SourceSyntaxNode[] {
  const cached = sourceSyntaxNodes.get(module);
  if (cached) return cached;
  const nodes: SourceSyntaxNode[] = [];
  const visit = (
    value: unknown,
    parent?: Record<string, unknown>,
    grandparent?: Record<string, unknown>,
  ): void => {
    if (Array.isArray(value)) {
      for (const child of value) visit(child, parent, grandparent);
      return;
    }
    const node = object(value);
    if (!node) return;
    const type = node.type;
    if (typeof type === "string" && sourceSyntaxTypes.has(type))
      nodes.push({ node, parent, grandparent });
    if (type !== "ImportDeclaration" && type !== "TsTypeQuery")
      visitAstChildren(node, visit, node, parent);
  };
  visit(module);
  sourceSyntaxNodes.set(module, nodes);
  return nodes;
}

export function appendSyntaxReferences(
  result: string[],
  module: Record<string, unknown>,
  referencesForCall: (node: Record<string, unknown>) => string[],
  escaped: (syntax: SourceSyntaxNode) => boolean,
): void {
  // WHY: 呼出元ごとの判定は維持し、同じモジュールの構文と親子関係だけを再利用する。
  for (const syntax of sourceSyntax(module)) {
    const { node } = syntax;
    if (node.type === "CallExpression") result.push(...referencesForCall(node));
    else if (node.type === "Identifier" || node.type === "MemberExpression") {
      if (escaped(syntax)) result.push("!unresolved-executable");
    } else result.push(...declarationCode(node));
  }
}

export function functionNamed(
  module: Record<string, unknown>,
  name: string,
): Record<string, unknown> | undefined {
  const body = Array.isArray(module.body) ? module.body : [];
  return body
    .map((value) => {
      const node = object(value);
      return node?.type === "ExportDeclaration" ? object(node.declaration) : node;
    })
    .find(
      (node) => node?.type === "FunctionDeclaration" && object(node.identifier)?.value === name,
    );
}

export function parameterKey(
  fn: Record<string, unknown> | undefined,
  index: number,
): string | undefined {
  const params = Array.isArray(fn?.params) ? fn.params : [];
  return identifierKey(object(params[index])?.pat);
}

export function importKey(
  module: Record<string, unknown>,
  source: string,
  name: string,
): string | undefined {
  const body = Array.isArray(module.body) ? module.body : [];
  for (const value of body) {
    const node = object(value);
    if (node?.type !== "ImportDeclaration" || node.typeOnly || literal(node.source) !== source)
      continue;
    const specifiers = Array.isArray(node.specifiers) ? node.specifiers : [];
    const selected = specifiers
      .map(object)
      .find(
        (specifier) =>
          specifier?.type === "ImportSpecifier" &&
          !specifier.isTypeOnly &&
          (object(specifier.imported)?.value ?? object(specifier.local)?.value) === name,
      );
    if (selected) return identifierKey(selected.local);
  }
  return undefined;
}

export function callArguments(value: unknown, key: string | undefined): unknown[] | undefined {
  let node = object(value);
  if (node?.type === "AwaitExpression") node = object(node.argument);
  if (!key || node?.type !== "CallExpression" || identifierKey(node.callee) !== key)
    return undefined;
  const args = Array.isArray(node.arguments) ? node.arguments : [];
  return args.some((arg) => object(arg)?.spread)
    ? undefined
    : args.map((arg) => object(arg)?.expression);
}

export function memberOf(value: unknown, key: string | undefined, property: string): boolean {
  const node = object(value);
  return (
    key !== undefined &&
    node?.type === "MemberExpression" &&
    identifierKey(node.object) === key &&
    object(node.property)?.type === "Identifier" &&
    object(node.property)?.value === property
  );
}

export function functionStatements(
  fn: Record<string, unknown> | undefined,
): Record<string, unknown>[] {
  const body = object(fn?.body);
  return Array.isArray(body?.stmts)
    ? body.stmts.map(object).filter((node): node is Record<string, unknown> => node !== undefined)
    : [];
}

export function initializedVariables(
  fn: Record<string, unknown> | undefined,
  name: string,
): Array<{ declaration: Record<string, unknown>; index: number }> {
  const result: Array<{ declaration: Record<string, unknown>; index: number }> = [];
  const statements = functionStatements(fn);
  for (const [index, statement] of statements.entries()) {
    for (const declaration of variableDeclarations(statement)) {
      if (object(declaration.id)?.value !== name || hasReturnBefore(statements, index)) continue;
      result.push({ declaration, index });
    }
  }
  return result;
}

export function variableDeclarations(
  statement: Record<string, unknown>,
): Record<string, unknown>[] {
  if (statement.type !== "VariableDeclaration") return [];
  return Array.isArray(statement.declarations)
    ? statement.declarations
        .map(object)
        .filter((value): value is Record<string, unknown> => !!value)
    : [];
}

export function hasReturnBefore(statements: Record<string, unknown>[], index: number): boolean {
  return statements
    .slice(0, index)
    .some((prior) => astNodes(prior).some((node) => node.type === "ReturnStatement"));
}

export function initializedCall(
  fn: Record<string, unknown> | undefined,
  name: string,
  key: string | undefined,
): { args: unknown[]; key: string; index: number } | undefined {
  for (const { declaration, index } of initializedVariables(fn, name)) {
    const args = callArguments(declaration.init, key);
    const id = identifierKey(declaration.id);
    if (args && id) return { args, key: id, index };
  }
  return undefined;
}
