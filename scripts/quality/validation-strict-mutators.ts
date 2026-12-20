import os from "node:os";
import path from "node:path";
import { resolveOfficialRendererAssetInputs } from "../mermaid/official-renderer-asset-inputs";

export const strictRegistrationMutations = [
  [
    "missing CLI resolver import",
    "scripts/mermaid/diagram-update.ts",
    'import { resolveOfficialRendererAssetInputs } from "./official-renderer-asset-inputs";',
    "",
  ],
  [
    "missing context resolver import",
    "scripts/runtime-bundles/runtime-unused-contexts.ts",
    'import { resolveOfficialRendererAssetInputs } from "../mermaid/official-renderer-asset-inputs";',
    "",
  ],
  [
    "missing CLI resolver call",
    "scripts/mermaid/diagram-update.ts",
    "const assetInputs = resolveOfficialRendererAssetInputs(",
    "const assetInputs = otherResolver(",
  ],
  [
    "changed context home input",
    "scripts/runtime-bundles/runtime-unused-contexts.ts",
    "    inputs.home,",
    '    "/guessed-home",',
  ],
  [
    "missing strict context registration",
    "scripts/runtime-bundles/runtime-unused-contexts.ts",
    "    officialStrictUnusedContext(root, raw, inputs),",
    "",
  ],
  [
    "detached audit import",
    "scripts/runtime-bundles/runtime-unused-check.ts",
    'import { auditRuntimeUnused } from "./unused-audit";',
    'import { auditRuntimeUnused } from "./other-audit";',
  ],
  [
    "changed audit input binding",
    "scripts/runtime-bundles/unused-audit.ts",
    "runtimeUnusedContexts(root, inputs)",
    "runtimeUnusedContexts(root)",
  ],
  [
    "changed actual argv input",
    "scripts/runtime-bundles/runtime-unused-contexts.ts",
    "argv: process.argv.slice(2)",
    "argv: []",
  ],
  [
    "changed actual env input",
    "scripts/runtime-bundles/runtime-unused-contexts.ts",
    "env: process.env",
    "env: {}",
  ],
  [
    "changed actual cwd input",
    "scripts/runtime-bundles/runtime-unused-contexts.ts",
    "cwd: process.cwd()",
    'cwd: "/guessed-cwd"',
  ],
  [
    "changed actual home input",
    "scripts/runtime-bundles/runtime-unused-contexts.ts",
    "home: os.homedir()",
    'home: "/guessed-home"',
  ],
  [
    "changed resolver default",
    "scripts/mermaid/official-renderer-asset-inputs.ts",
    path
      .relative(
        path.resolve(import.meta.dir, "../.."),
        resolveOfficialRendererAssetInputs(
          [],
          {},
          path.resolve(import.meta.dir, "../.."),
          os.homedir(),
        ).mermaidJs,
      )
      .replaceAll(path.sep, "/"),
    "~/.local/katana/other.min.js",
  ],
] as const;
