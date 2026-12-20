import type { parseSync } from "@swc/core";
import type {
  ExternalToolBinding,
  ExternalToolResolver,
  NativeConsumerBinding,
  UnitExecutableBinding,
} from "./graph-foundation";
import { sourceCodeFromModule } from "./graph-source-code";

export function referenceImporter(reference: string, target: string): string | undefined {
  return reference.startsWith(".") ||
    reference.startsWith("#") ||
    reference.startsWith("!execute-local:")
    ? target
    : undefined;
}

export function managedReferences(
  target: string,
  importer: string | undefined,
  importerSource: string | undefined,
  read: (name: string) => string | undefined,
  errors: string[],
  onUnitBinding: (binding: UnitExecutableBinding) => void,
  resolveExternalTool: ExternalToolResolver | undefined,
  onExternalToolBinding: (binding: ExternalToolBinding) => void,
  onNativeConsumerBinding: (binding: NativeConsumerBinding) => void,
  parseModule: (source: string) => ReturnType<typeof parseSync>,
): { source?: string; references: string[] } {
  const source = read(target);
  if (source === undefined) {
    errors.push(`missing code: ${target}`);
    return { references: [] };
  }
  if (!/\.[cm]?[jt]sx?$/.test(target)) return { source, references: [] };
  return {
    source,
    references: sourceCodeFromModule(
      source,
      {
        name: target,
        ...(importer ? { importer } : {}),
        ...(importerSource !== undefined ? { importerSource } : {}),
        read,
        onUnitBinding,
        ...(resolveExternalTool ? { resolveExternalTool } : {}),
        onExternalToolBinding,
        onNativeConsumerBinding,
      },
      parseModule(source),
    ),
  };
}
