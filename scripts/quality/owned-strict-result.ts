import { parseSync } from "@swc/core";
import { z } from "zod";
import { astObject, browserAstNodes } from "../runtime-bundles/runtime-unused-origin";
import { strictInputAst } from "./owned-strict-ast";
import { strictIdentifierBinding, strictIdentifierOccurrence } from "./owned-strict-bindings";
import { strictCliRendererOwnershipVerified } from "./owned-strict-renderer";
import { STRICT_CLI_RESULT_KEYS, STRICT_CLI_RESULT_PREDECESSORS } from "./owned-strict-signatures";

export function strictCliResultOwnershipVerified(
  module: Record<string, unknown>,
  parser: Record<string, unknown>,
): boolean {
  const statements = z.array(astObject).parse(astObject.parse(parser.body).stmts),
    declarations = z.array(astObject).parse(statements[1]?.declarations),
    selected = declarations[0],
    returned = statements.at(-1);
  const returns = browserAstNodes(parser).filter(({ node }) => node.type === "ReturnStatement");
  if (
    !selected ||
    returned?.type !== "ReturnStatement" ||
    returns.length !== 1 ||
    statements.length !== 9 ||
    strictInputAst(statements.slice(2, -1)) !==
      strictInputAst(parseSync(STRICT_CLI_RESULT_PREDECESSORS, { syntax: "typescript" }).body)
  )
    return false;
  const result = astObject.parse(returned.argument);
  if (result.type !== "ObjectExpression") return false;
  const properties = z.array(astObject).parse(result.properties),
    spread = properties[3];
  if (
    properties.length !== STRICT_CLI_RESULT_KEYS.length ||
    !properties.every(
      (property, index) => strictCliResultKey(property) === STRICT_CLI_RESULT_KEYS[index],
    ) ||
    !spread ||
    !strictIdentifierBinding(selected.id, spread.arguments)
  )
    return false;
  // 選択結果の別名への流出・代入は、正規宣言と返却spread以外の参照として拒否する。
  const uses = browserAstNodes(module).filter(
    ({ node }) => node.type === "Identifier" && node.value === "assetInputs",
  );
  return (
    uses.length === 2 &&
    uses.every(
      ({ node }) =>
        strictIdentifierOccurrence(node, selected.id) ||
        strictIdentifierOccurrence(node, spread.arguments),
    ) &&
    strictCliRendererOwnershipVerified(module)
  );
}

function strictCliResultKey(property: Record<string, unknown>): string | undefined {
  if (property.type === "Identifier") return String(property.value);
  if (property.type === "SpreadElement") return "...assetInputs";
  if (property.type !== "KeyValueProperty") return undefined;
  const key = astObject.parse(property.key);
  return key.type === "Identifier" ? String(key.value) : undefined;
}
