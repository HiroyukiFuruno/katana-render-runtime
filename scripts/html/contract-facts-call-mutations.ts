import { expect, test } from "bun:test";
import {
  nativeWidthFactsCaller,
  nativeWidthFactsRead,
  nativeWidthFactsSource,
} from "./contract-width-fixtures";
import { sourceCode } from "./harness-contract-graph";

export const nativeWidthFactsCallMutations = [
  ["wrong executable", '"just"', '"bun"'],
  ["wrong recipe", '"native-width-hash-facts"', '"mathjax-consumer-facts"'],
  [
    "wrong root expression",
    'path.resolve(import.meta.dir, "../..")',
    'path.resolve(import.meta.dir, "..")',
  ],
  ["wrong realpath input", "fs.realpathSync(sourceRoot)", "fs.realpathSync(repositoryRoot)"],
  [
    "reordered data arguments",
    "repositoryRoot, actualSourceRoot]",
    "actualSourceRoot, repositoryRoot]",
  ],
  ["wrong cwd", "cwd: repositoryRoot", "cwd: actualSourceRoot"],
  [
    "extra argv",
    '"native-width-hash-facts", repositoryRoot, actualSourceRoot]',
    '"native-width-hash-facts", repositoryRoot, actualSourceRoot, "extra"]',
  ],
  [
    "shadowed Bun",
    "inspectNativeWidthHashFacts(\n  sourceRoot: string,",
    "inspectNativeWidthHashFacts(\n  Bun: unknown,\n  sourceRoot: string,",
  ],
  [
    "shadowed path import",
    "inspectNativeWidthHashFacts(\n  sourceRoot: string,",
    "inspectNativeWidthHashFacts(\n  path: unknown,\n  sourceRoot: string,",
  ],
  [
    "shadowed fs import",
    "inspectNativeWidthHashFacts(\n  sourceRoot: string,",
    "inspectNativeWidthHashFacts(\n  fs: unknown,\n  sourceRoot: string,",
  ],
  [
    "reassigned path import",
    "const repositoryRoot = path.resolve(",
    "path = {} as typeof path;\n  const repositoryRoot = path.resolve(",
  ],
  [
    "reassigned fs import",
    "const actualSourceRoot = fs.realpathSync(",
    "fs = {} as typeof fs;\n  const actualSourceRoot = fs.realpathSync(",
  ],
  [
    "reassigned repository root",
    "const child = Bun.spawnSync(",
    "repositoryRoot = sourceRoot;\n  const child = Bun.spawnSync(",
  ],
  [
    "reassigned actual source root",
    "const child = Bun.spawnSync(",
    "actualSourceRoot = repositoryRoot;\n  const child = Bun.spawnSync(",
  ],
  [
    "reassigned source parameter",
    "const child = Bun.spawnSync(",
    "sourceRoot = repositoryRoot;\n  const child = Bun.spawnSync(",
  ],
  ["duplicate call", "\n  const stdout =", "\n  Bun.spawnSync([unbound]);\n  const stdout ="],
] as const;
export function contractFactsCallMutations(): void {
  test.each(nativeWidthFactsCallMutations)(
    "NativeWidth facts route rejects %s",
    (_name, before, after) => {
      expect(nativeWidthFactsSource).toContain(before);
      const changed = nativeWidthFactsSource.replace(before, after);
      expect(changed).not.toBe(nativeWidthFactsSource);
      expect(
        sourceCode(changed, { name: nativeWidthFactsCaller, read: nativeWidthFactsRead }),
      ).toContain("!unresolved-executable");
    },
  );
}
