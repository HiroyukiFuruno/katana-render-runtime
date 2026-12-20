import { createHash } from "node:crypto";
import fs from "node:fs";
import path from "node:path";
import {
  isCallExpression,
  isIdentifier,
  isImportDeclaration,
  isImportSpecifier,
  isNewExpression,
  isStringLiteral,
  type Node,
} from "typescript/ast";
import { type API, SymbolFlags } from "typescript/sync";
import type { z } from "zod";

import type { requestSchema } from "./semantic-request";

export function verifySequenceVmPins(
  root: string,
  pins: NonNullable<z.infer<typeof requestSchema>["vmOwner"]>["pins"],
) {
  const names = [
    "crates/katana-render-runtime/src/markdown/mermaid_renderer/js_runtime/svg_sequence_activation_fixes.js",
    "scripts/mermaid/svg_sequence_activation_fixes_test.ts",
  ];
  if (pins.map((pin) => pin.sourcePath).join("\0") !== names.join("\0"))
    throw new Error("unknown sequence VM owner inventory");
  for (const pin of pins) {
    const file = path.join(root, pin.sourcePath);
    if (
      fs.realpathSync(file) !== file ||
      createHash("sha256").update(fs.readFileSync(file)).digest("hex") !== pin.sourceSha256
    )
      throw new Error("sequence VM physical owner changed");
  }
  return names;
}

type SemanticProject = NonNullable<
  ReturnType<ReturnType<API["createSnapshot"]>["getConfiguredProject"]>
>;
export function verifySequenceVmSourceUses(
  nodes: readonly Node[],
  declarationName: Node,
  checker: SemanticProject["checker"],
  runSymbolId: number,
) {
  for (const node of nodes) {
    if (node === declarationName) continue;
    if (
      !node.parent ||
      !isCallExpression(node.parent) ||
      node.parent.arguments?.[0] !== node ||
      !isIdentifier(node.parent.expression) ||
      checker.getSymbolAtLocation(node.parent.expression)?.id !== runSymbolId
    )
      throw new Error("sequence VM source binding write/unknown use");
  }
}

export function verifySequenceVmImport(
  symbol: Parameters<SemanticProject["checker"]["getReferencesToSymbolInFile"]>[1],
  module: string,
) {
  const declaration = symbol.declarations[0]?.resolve(),
    imported = declaration?.parent?.parent?.parent;
  if (
    symbol.declarations.length !== 1 ||
    !declaration ||
    !isImportSpecifier(declaration) ||
    declaration.isTypeOnly ||
    !imported ||
    !isImportDeclaration(imported) ||
    !isStringLiteral(imported.moduleSpecifier) ||
    ![module, `node:${module}`].includes(imported.moduleSpecifier.text)
  )
    throw new Error("sequence VM actual import module differs");
}

export function verifySequenceVmUrl(
  root: string,
  caller: string,
  at: number,
  project: SemanticProject,
) {
  const symbol = project.checker.getSymbolAtPosition(caller, at);
  const paths = [
    path.join(
      root,
      `node_modules/@typescript/typescript-${process.platform}-${process.arch}/lib/lib.dom.d.ts`,
    ),
    path.join(root, "node_modules/bun-types/globals.d.ts"),
    path.join(root, "node_modules/@types/node/web-globals/url.d.ts"),
  ].map((file) => fs.realpathSync(file));
  if (
    symbol?.name !== "URL" ||
    symbol.flags & SymbolFlags.Alias ||
    !symbol.valueDeclaration ||
    !symbol.declarations.length ||
    symbol.declarations.some((handle) => {
      const node = handle.resolve();
      return !node || !paths.includes(fs.realpathSync(node.getSourceFile().fileName));
    })
  )
    throw new Error("sequence VM URL constructor is not current builtin");
  const refs = project.checker.getReferencesToSymbolInFile(caller, symbol);
  if (
    refs.length !== 1 ||
    refs.some((handle) => {
      const node = handle.resolve();
      return (
        !node ||
        node.getStart() !== at ||
        !node.parent ||
        !isNewExpression(node.parent) ||
        node.parent.expression !== node ||
        project.checker.getSymbolAtLocation(node)?.id !== symbol.id
      );
    })
  )
    throw new Error("sequence VM builtin URL write/unknown use");
}
