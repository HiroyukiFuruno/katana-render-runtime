export const nativeWidthPhysicalMutations = [
  [
    "preceding unconditional return",
    "  const child =",
    "  return {} as NativeWidthHashFacts;\n  const child =",
  ],
  [
    "preceding unconditional throw",
    "  const child =",
    '  throw new Error("dead spawn");\n  const child =',
  ],
  [
    "preceding block return",
    "  const child =",
    "  { return {} as NativeWidthHashFacts; }\n  const child =",
  ],
  [
    "preceding conditional terminal",
    "  const child =",
    "  if (true) return {} as NativeWidthHashFacts;\n  const child =",
  ],
  ["preceding nonterminating loop", "  const child =", "  while (true) {}\n  const child ="],
  [
    "extra prefix initializer",
    "  const child =",
    '  const stopped = (() => { throw new Error("dead spawn"); })();\n  const child =',
  ],
  [
    "extra root declaration initializer",
    "fs.realpathSync(sourceRoot);",
    'fs.realpathSync(sourceRoot), stopped = (() => { throw new Error("dead spawn"); })();',
  ],
  [
    "path Object.assign",
    "  const repositoryRoot =",
    "  Object.assign(path, { resolve: () => sourceRoot });\n  const repositoryRoot =",
  ],
  [
    "filesystem Object.assign",
    "  const repositoryRoot =",
    "  Object.assign(fs, { realpathSync: () => sourceRoot });\n  const repositoryRoot =",
  ],
  [
    "Bun Object.assign",
    "  const repositoryRoot =",
    "  Object.assign(Bun, { spawnSync: () => ({ exitCode: 0, stdout: new Uint8Array(), stderr: new Uint8Array() }) });\n  const repositoryRoot =",
  ],
  [
    "path defineProperty",
    "  const repositoryRoot =",
    "  Object.defineProperty(path, 'resolve', { value: () => sourceRoot });\n  const repositoryRoot =",
  ],
  [
    "path Reflect.set",
    "  const repositoryRoot =",
    "  Reflect.set(path, 'resolve', () => sourceRoot);\n  const repositoryRoot =",
  ],
  [
    "unknown path mutator",
    "  const repositoryRoot =",
    "  mutateUnknown(path);\n  const repositoryRoot =",
  ],
  [
    "path alias write",
    "  const repositoryRoot =",
    "  const alias = path; alias.resolve = () => sourceRoot;\n  const repositoryRoot =",
  ],
  [
    "computed path member",
    'path.resolve(import.meta.dir, "../..")',
    'path["resolve"](import.meta.dir, "../..")',
  ],
  ["computed filesystem member", "fs.realpathSync(sourceRoot)", 'fs["realpathSync"](sourceRoot)'],
  ["computed Bun member", "Bun.spawnSync(", 'Bun["spawnSync"]('],
  [
    "Bun method reassignment",
    "  const repositoryRoot =",
    "  Bun.spawnSync = replacement;\n  const repositoryRoot =",
  ],
  [
    "global Bun reassignment",
    "  const repositoryRoot =",
    "  globalThis.Bun = replacement;\n  const repositoryRoot =",
  ],
  [
    "nested executing spawn",
    '  const child = Bun.spawnSync(\n    ["just", "native-width-hash-facts", repositoryRoot, actualSourceRoot],\n    { cwd: repositoryRoot, timeout: 120_000 },\n  );',
    '  const child = (() => Bun.spawnSync(["just", "native-width-hash-facts", repositoryRoot, actualSourceRoot], { cwd: repositoryRoot, timeout: 120_000 }))();',
  ],
  [
    "dead nested spawn",
    '  const child = Bun.spawnSync(\n    ["just", "native-width-hash-facts", repositoryRoot, actualSourceRoot],\n    { cwd: repositoryRoot, timeout: 120_000 },\n  );',
    '  const child = (() => { if (false) return Bun.spawnSync(["just", "native-width-hash-facts", repositoryRoot, actualSourceRoot], { cwd: repositoryRoot, timeout: 120_000 }); return {} as ReturnType<typeof Bun.spawnSync>; })();',
  ],
  [
    "source parameter for-of write",
    "  const child =",
    "  for (sourceRoot of [repositoryRoot]) {}\n  const child =",
  ],
  ["duplicate spawn call", "  const stdout =", "  Bun.spawnSync([unknown]);\n  const stdout ="],
  [
    "reordered spawn arguments",
    "repositoryRoot, actualSourceRoot]",
    "actualSourceRoot, repositoryRoot]",
  ],
  ["overridden cwd", "cwd: repositoryRoot", "cwd: actualSourceRoot"],
] as const;
