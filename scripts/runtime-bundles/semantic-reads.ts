import {
  isArrayLiteralExpression,
  isBinaryExpression,
  isClassDeclaration,
  isConditionalExpression,
  isElementAccessExpression,
  isFunctionDeclaration,
  isNewExpression,
  isPropertyAccessExpression,
  isTypeOfExpression,
  isVariableDeclaration,
  isVariableDeclarationList,
  type Node,
  NodeFlags,
  SyntaxKind,
} from "typescript/ast";
import type { API } from "typescript/sync";

export function supportedDeclaration(node: Node) {
  return isFunctionDeclaration(node) || isVariableDeclaration(node) || isClassDeclaration(node);
}

function boundedExpressionRead(node: Node, parent: Node): boolean | undefined {
  if (isTypeOfExpression(parent)) return parent.expression === node;
  if (isArrayLiteralExpression(parent)) {
    const owner = parent.parent,
      list = owner?.parent;
    // 配列はdestructuringの書込み先にもなるため、実consumerのconst初期値だけを認める。
    if (
      !parent.elements.some((element) => element === node) ||
      !owner ||
      !isVariableDeclaration(owner) ||
      owner.initializer !== parent ||
      !list ||
      !isVariableDeclarationList(list) ||
      (list.flags & NodeFlags.BlockScoped) !== NodeFlags.Const
    )
      throw new Error("unbounded array value shape");
    return true;
  }
  // property書込みでもreceiver/indexのbinding自体は読み出す。property名はbinding readにしない。
  if (isPropertyAccessExpression(parent)) return parent.expression === node;
  if (isElementAccessExpression(parent))
    return parent.expression === node || parent.argumentExpression === node;
  if (isNewExpression(parent))
    return (
      parent.expression === node || parent.arguments?.some((argument) => argument === node) === true
    );
  if (isConditionalExpression(parent))
    return parent.condition === node || parent.whenTrue === node || parent.whenFalse === node;
  return undefined;
}

export function isRead(
  node: Node,
  symbolId: number,
  project: NonNullable<ReturnType<ReturnType<API["createSnapshot"]>["getConfiguredProject"]>>,
) {
  const parent = node.parent;
  if (!parent) throw new Error("missing semantic reference parent");
  if (supportedDeclaration(parent) && parent.name === node) return false;
  for (let owner: Node | undefined = parent; owner; owner = owner.parent)
    if (
      supportedDeclaration(owner) &&
      owner.name &&
      project.checker.getSymbolAtLocation(owner.name)?.id === symbolId
    )
      return false;
  if (
    isBinaryExpression(parent) &&
    parent.left === node &&
    parent.operatorToken.kind >= SyntaxKind.FirstAssignment &&
    parent.operatorToken.kind <= SyntaxKind.LastAssignment
  )
    return false;
  const expressionRead = boundedExpressionRead(node, parent);
  if (expressionRead !== undefined) {
    if (!expressionRead) throw new Error("non-value semantic expression reference");
    return true;
  }
  // 未評価の式を使用証明へ昇格させず、現在のKRR consumer形だけを許可する。
  const known = [
    SyntaxKind.CallExpression,
    SyntaxKind.PropertyAssignment,
    SyntaxKind.ReturnStatement,
    SyntaxKind.VariableDeclaration,
    SyntaxKind.BinaryExpression,
  ];
  if (!known.includes(parent.kind)) throw new Error("unbounded semantic read shape");
  return true;
}
