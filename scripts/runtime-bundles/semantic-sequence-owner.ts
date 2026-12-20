import fs from "node:fs";
import path from "node:path";
import {
  isCallExpression,
  isVariableDeclaration,
  isVariableDeclarationList,
  type Node,
  NodeFlags,
  SyntaxKind,
} from "typescript/ast";
import { type API, SymbolFlags } from "typescript/sync";
import type { z } from "zod";

import type { requestSchema } from "#semantic/request";
import {
  verifySequenceVmImport,
  verifySequenceVmPins,
  verifySequenceVmSourceUses,
  verifySequenceVmUrl,
} from "#semantic/sequence-imports";

export function inspectSequenceVmOwner(
  request: z.infer<typeof requestSchema>,
  snapshot: ReturnType<API["createSnapshot"]>,
) {
  const owner = request.vmOwner;
  if (!owner) return;
  const names = verifySequenceVmPins(request.cwd, owner.pins);
  const project = snapshot.getConfiguredProject(owner.config),
    caller = path.join(request.cwd, names[1] ?? "");
  if (
    !project ||
    project.program.getSyntacticDiagnostics().length ||
    project.program.getBindDiagnostics().length
  )
    throw new Error("invalid sequence VM owner project");
  const references = (symbol: Parameters<typeof project.checker.getReferencesToSymbolInFile>[1]) =>
    project.checker.getReferencesToSymbolInFile(caller, symbol).map((handle) => {
      const node = handle.resolve();
      if (
        !node ||
        node.getSourceFile().fileName !== caller ||
        project.checker.getSymbolAtLocation(node)?.id !== symbol.id
      )
        throw new Error("different sequence VM symbol reference");
      return node;
    });
  const alias = (at: number, expected: string, module: string) => {
    const symbol = project.checker.getSymbolAtPosition(caller, at);
    if (!symbol || symbol.name !== expected || !(symbol.flags & SymbolFlags.Alias))
      throw new Error("sequence VM import alias differs");
    verifySequenceVmImport(symbol, module);
    const resolved = project.checker.getAliasedSymbol(symbol);
    if (
      resolved.name !== expected ||
      !resolved.declarations.length ||
      resolved.declarations.some((handle) => {
        const declaration = handle.resolve();
        return (
          !declaration ||
          fs.realpathSync(declaration.getSourceFile().fileName) !==
            fs.realpathSync(path.join(request.cwd, `node_modules/@types/node/${module}.d.ts`))
        );
      })
    )
      throw new Error("sequence VM Node import target differs");
    const nodes = references(symbol);
    if (
      nodes.some(
        (node) =>
          node.parent?.kind !== SyntaxKind.ImportSpecifier &&
          !(node.parent && isCallExpression(node.parent) && node.parent.expression === node),
      )
    )
      throw new Error("sequence VM imported binding write/unknown use");
    const node = nodes.find((node) => node.getStart() === at);
    if (!node?.parent || !isCallExpression(node.parent) || node.parent.expression !== node)
      throw new Error("sequence VM alias is not direct call");
    return { symbol, call: node.parent };
  };
  verifySequenceVmUrl(request.cwd, caller, owner.urlConstructorStart, project);
  const read = alias(owner.readFileStart, "readFileSync", "fs"),
    create = alias(owner.createContextStart, "createContext", "vm"),
    load = alias(owner.loadCalleeStart, "runInContext", "vm"),
    lookup = alias(owner.lookupCalleeStart, "runInContext", "vm");
  if (load.symbol.id !== lookup.symbol.id) throw new Error("different sequence VM run alias");
  const loaded = project.checker.getSymbolAtPosition(caller, owner.sourceBindingStart),
    context = project.checker.getSymbolAtPosition(caller, owner.loadContextStart);
  const declaration = loaded?.valueDeclaration?.resolve(),
    contextDeclaration = context?.valueDeclaration?.resolve();
  const constDeclaration = (node: Node | undefined) =>
    node &&
    isVariableDeclaration(node) &&
    node.parent &&
    isVariableDeclarationList(node.parent) &&
    (node.parent.flags & NodeFlags.BlockScoped) === NodeFlags.Const;
  if (
    !loaded ||
    !context ||
    !declaration ||
    !isVariableDeclaration(declaration) ||
    !contextDeclaration ||
    !isVariableDeclaration(contextDeclaration) ||
    !constDeclaration(declaration) ||
    !constDeclaration(contextDeclaration) ||
    declaration.initializer !== read.call ||
    contextDeclaration.initializer !== create.call ||
    project.checker.getSymbolAtPosition(caller, owner.loadSourceStart)?.id !== loaded.id ||
    project.checker.getSymbolAtPosition(caller, owner.lookupContextStart)?.id !== context.id
  )
    throw new Error("sequence VM source/context binding differs");
  if (
    references(context).length !== 3 ||
    references(context).some(
      (node) =>
        ![
          contextDeclaration.name.getStart(),
          owner.loadContextStart,
          owner.lookupContextStart,
        ].includes(node.getStart()),
    )
  )
    throw new Error("sequence VM context escapes/rebinds");
  verifySequenceVmSourceUses(references(loaded), declaration.name, project.checker, load.symbol.id);
  const literal = lookup.call.arguments?.[0];
  if (
    literal?.kind !== SyntaxKind.StringLiteral ||
    literal.getStart() !== owner.literalSpan.start ||
    literal.end !== owner.literalSpan.end ||
    load.call.arguments?.[1]?.getStart() !== owner.loadContextStart ||
    lookup.call.arguments?.[1]?.getStart() !== owner.lookupContextStart
  )
    throw new Error("sequence VM literal/call span differs");
}
