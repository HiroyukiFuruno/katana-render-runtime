import type { Expression, Module } from "@swc/core";

type Item = Module["body"][number];

function entries(value: Expression): boolean {
  const array =
    value.type === "TsConstAssertion" || value.type === "TsAsExpression" ? value.expression : value;
  return (
    array.type === "ArrayExpression" &&
    array.elements.length > 0 &&
    array.elements.every((item) => item && !item.spread)
  );
}

function fromTable(value: Expression, arrays: Set<string>): boolean {
  if (value.type !== "CallExpression" || value.callee.type !== "MemberExpression") return false;
  const { object, property } = value.callee;
  const fn = value.arguments[0]?.expression;
  return (
    object.type === "Identifier" &&
    arrays.has(object.value) &&
    property.type === "Identifier" &&
    property.value === "flatMap" &&
    fn?.type === "ArrowFunctionExpression" &&
    !fn.async &&
    "elements" in fn.body &&
    entries(fn.body)
  );
}

function collectArrays(statement: Item, arrays: Set<string>): void {
  if (statement.type !== "VariableDeclaration" || statement.kind !== "const") return;
  for (const row of statement.declarations) {
    if (row.id.type !== "Identifier" || !row.init) continue;
    if (entries(row.init) || fromTable(row.init, arrays)) arrays.add(row.id.value);
  }
}

function testCall(node: Item): boolean {
  if (node.type !== "ExpressionStatement" || node.expression.type !== "CallExpression")
    return false;
  const receiver = node.expression.callee;
  return (
    receiver.type === "Identifier" &&
    receiver.value === "test" &&
    node.expression.arguments.length >= 2
  );
}

// 副作用importでは静的に要素を特定できるfor-ofか、直接の登録だけを数える。
export function sideEffectTests(body: Module["body"]): boolean {
  const arrays = new Set<string>();
  for (const statement of body) {
    collectArrays(statement, arrays);
    if (testCall(statement)) return true;
    if (statement.type !== "ForOfStatement") continue;
    const iterable = statement.right;
    const nonempty =
      entries(iterable) || (iterable.type === "Identifier" && arrays.has(iterable.value));
    if (nonempty && testCall(statement.body)) return true;
  }
  return false;
}
