import { createHash } from "node:crypto";
import fs from "node:fs";
import path from "node:path";
import { isClassDeclaration, isVariableDeclaration, SyntaxKind } from "typescript/ast";
import { type API, SymbolFlags } from "typescript/sync";
import type { z } from "zod";

import type { requestSchema } from "./semantic-request";

function assertEntrypointPins(
  root: string,
  pins: NonNullable<z.infer<typeof requestSchema>["owner"]>["pins"],
) {
  const base = "crates/katana-render-runtime/src/markdown/diagram_runtime/source";
  const names = [
    `${base}/mermaid/runtime_entrypoint.ts`,
    `${base}/mermaid/runtime_definition.ts`,
    `${base}/shared/runtime_bundle.ts`,
    "scripts/runtime-bundles/runtime-bundle-definitions.ts",
    "package.json",
  ];
  if (pins.map((pin) => pin.sourcePath).join("\0") !== names.join("\0"))
    throw new Error("unknown entrypoint owner inventory");
  for (const pin of pins) {
    const file = path.join(root, pin.sourcePath);
    if (
      fs.realpathSync(file) !== file ||
      createHash("sha256").update(fs.readFileSync(file)).digest("hex") !== pin.sourceSha256
    )
      throw new Error("entrypoint owner source changed");
  }
  return names;
}

export function inspectEntrypointOwner(
  request: z.infer<typeof requestSchema>,
  snapshot: ReturnType<API["createSnapshot"]>,
) {
  const owner = request.owner;
  if (!owner) return;
  const names = assertEntrypointPins(request.cwd, owner.pins);
  const project = snapshot.getConfiguredProject(owner.config);
  if (
    !project ||
    project.program.getSyntacticDiagnostics().length ||
    project.program.getBindDiagnostics().length ||
    names
      .slice(0, 4)
      .some(
        (name) => project.program.getSemanticDiagnostics(path.join(request.cwd, name)).length > 0,
      )
  )
    throw new Error("invalid entrypoint owner project");
  const producer = path.join(request.cwd, names[0] ?? ""),
    definition = path.join(request.cwd, names[1] ?? ""),
    shared = path.join(request.cwd, names[2] ?? "");
  const alias = (at: number, expected: string, target: string, from = definition) => {
    const symbol = project.checker.getSymbolAtPosition(from, at);
    if (!symbol || symbol.name !== expected || !(symbol.flags & SymbolFlags.Alias))
      throw new Error("entrypoint owner import symbol differs");
    const resolved = project.checker.getAliasedSymbol(symbol),
      declaration = resolved.valueDeclaration?.resolve();
    if (
      resolved.name !== expected ||
      resolved.declarations.length !== 1 ||
      !declaration ||
      declaration.getSourceFile().fileName !== target
    )
      throw new Error("entrypoint owner alias target differs");
    return resolved;
  };
  const exported = alias(owner.argumentStart, "MERMAID_RUNTIME_ENTRYPOINT", producer),
    constructorSymbol = alias(owner.constructorStart, "RuntimeBundleDefinition", shared);
  const factory = alias(
    owner.registryStart,
    "MermaidRuntimeBundleDefinition",
    definition,
    path.join(request.cwd, names[3] ?? ""),
  );
  const factoryDeclaration = factory.valueDeclaration?.resolve();
  if (
    !factoryDeclaration ||
    !isVariableDeclaration(factoryDeclaration) ||
    factoryDeclaration.initializer?.kind !== SyntaxKind.ObjectLiteralExpression
  )
    throw new Error("entrypoint owner registry factory differs");
  const constructorDeclaration = constructorSymbol.valueDeclaration?.resolve();
  if (!constructorDeclaration || !isClassDeclaration(constructorDeclaration))
    throw new Error("entrypoint owner constructor is not class");
  const declared = project.checker.getSymbolAtPosition(producer, owner.exportStart),
    declaration = declared?.valueDeclaration?.resolve();
  if (
    declared?.id !== exported.id ||
    !declaration ||
    !isVariableDeclaration(declaration) ||
    declaration.initializer?.kind !== SyntaxKind.NoSubstitutionTemplateLiteral ||
    declaration.initializer.getStart() !== owner.literalSpan.start ||
    declaration.initializer.end !== owner.literalSpan.end
  )
    throw new Error("entrypoint owner export/template shadow or span differs");
}
