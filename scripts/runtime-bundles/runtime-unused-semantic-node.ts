import { createHash } from "node:crypto";
import fs from "node:fs";
import { createRequire } from "node:module";
import { isVariableDeclaration, SyntaxKind } from "typescript/ast";
import { API } from "typescript/sync";
import { z } from "zod";
import { inspectEntrypointOwner } from "#semantic/entrypoint";
import { isRead, supportedDeclaration } from "#semantic/reads";
import { requestSchema } from "#semantic/request";
import { inspectSequenceVmOwner } from "#semantic/sequence-owner";

export function inspectSemanticNodeRequest(value: unknown) {
  const request = requestSchema.parse(value);
  const assertCode = () => {
    if (
      !fs.lstatSync(request.file).isFile() ||
      fs.lstatSync(request.file).isSymbolicLink() ||
      createHash("sha256").update(fs.readFileSync(request.file)).digest("hex") !==
        request.codeSha256
    )
      throw new Error("semantic program bytes changed");
  };
  assertCode();
  const api = new API({ cwd: request.cwd });
  try {
    const snapshot = api.createSnapshot({
      openProjects: [
        request.config,
        ...(request.owner ? [request.owner.config] : []),
        ...(request.vmOwner ? [request.vmOwner.config] : []),
      ],
    });
    try {
      inspectEntrypointOwner(request, snapshot);
      inspectSequenceVmOwner(request, snapshot);
      const project = snapshot.getConfiguredProject(request.config);
      if (
        !project ||
        project.program.getSourceFileNames().join("\0") !== request.file ||
        project.program.getSyntacticDiagnostics().length ||
        project.program.getBindDiagnostics().length
      )
        throw new Error("changed isolated semantic realm");
      const rows = request.declarations.map((item) => {
        const symbol = project.checker.getSymbolAtPosition(request.file, item.start);
        if (!symbol || symbol.name !== item.symbol || symbol.declarations.length !== 1)
          throw new Error("missing/ambiguous declaration symbol");
        const declaration = symbol.valueDeclaration?.resolve();
        if (
          !declaration ||
          !supportedDeclaration(declaration) ||
          !declaration.name ||
          declaration.name.getStart() !== item.start ||
          declaration.name.end !== item.end
        )
          throw new Error("declaration UTF16 span mismatch");
        const owner = isVariableDeclaration(declaration)
          ? declaration.parent?.parent?.parent
          : declaration.parent;
        if (owner?.kind !== SyntaxKind.SourceFile) throw new Error("non-global declaration symbol");
        const reads = project.checker
          .getReferencesToSymbolInFile(request.file, symbol)
          .flatMap((handle) => {
            const node = handle.resolve();
            if (
              !node ||
              node.getSourceFile().fileName !== request.file ||
              project.checker.getSymbolAtLocation(node)?.id !== symbol.id
            )
              throw new Error("different semantic reference symbol/realm");
            return isRead(node, symbol.id, project)
              ? [{ start: node.getStart(), end: node.end }]
              : [];
          });
        return { symbol: item.symbol, reads };
      });
      const pkg: unknown = createRequire(import.meta.url)("typescript/package.json");
      assertCode();
      inspectEntrypointOwner(request, snapshot);
      inspectSequenceVmOwner(request, snapshot);
      return {
        nodeVersion: process.version,
        typescriptVersion: z.object({ version: z.literal("7.1.2") }).parse(pkg).version,
        api: "typescript/sync",
        ownerVerified: Boolean(request.owner),
        vmOwnerVerified: Boolean(request.vmOwner),
        rows,
      };
    } finally {
      snapshot.dispose();
    }
  } finally {
    api.close();
  }
}

if (process.argv[1] === new URL(import.meta.url).pathname) {
  const input = process.argv[2];
  if (!input || process.argv.length !== 3)
    throw new Error("semantic helper requires one request file");
  console.log(
    JSON.stringify(inspectSemanticNodeRequest(JSON.parse(fs.readFileSync(input, "utf8")))),
  );
}
