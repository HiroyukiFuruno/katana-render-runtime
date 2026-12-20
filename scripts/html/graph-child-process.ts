import { childCode } from "./graph-child-interpreter";
import { isCode, literal, object } from "./graph-foundation";
import { externalCommand, importDirectoryJoin } from "./graph-rtk-process";
import { commandCode, identifierKey, shellWords } from "./graph-shell-process";
import type { ResolvedStaticBindings } from "./graph-static-bindings";
import { SHELL_WORD_PATTERN } from "./graph-static-bindings";

export function runtimeBundleMetadataProbe(words: string[], elements: unknown[]): boolean {
  const approved = [
    ["just", "--version"],
    ["bash", "--version"],
    ["node", "--version"],
    ["node", "node_modules/@moonrepo/cli/moon.js", "--version"],
  ];
  return (
    !elements.some((element) => object(element)?.spread) &&
    approved.some(
      (argv) =>
        argv.length === words.length &&
        argv.every(
          (word, index) =>
            words[index] === word && literal(object(elements[index])?.expression) === word,
        ),
    )
  );
}

export function ownRuntime(value: unknown): boolean {
  const node = object(value);
  return (
    node?.type === "MemberExpression" &&
    identifierKey(node.object) === "process:1" &&
    object(node.property)?.type === "Identifier" &&
    object(node.property)?.value === "execPath"
  );
}

export function relativeChildCode(
  elements: unknown[],
  words: string[],
  bindings: Set<string>,
  staticBindings: ResolvedStaticBindings,
): string | undefined {
  if (!["bun", "node", "python", "python3", "bash", "sh"].includes(words[0] ?? ""))
    return undefined;
  const scriptIndex = words[0] === "node" && words[1] === "--experimental-strip-types" ? 2 : 1;
  const expression = object(elements[scriptIndex]);
  if (expression?.spread) return undefined;
  return (
    importDirectoryJoin(expression?.expression, bindings) ??
    staticBindings.importPaths.get(identifierKey(expression?.expression) ?? "")
  );
}

export function externalDataCommand(words: string[], elements: unknown[]): boolean {
  const exact = (index: number, value: string): boolean =>
    literal(object(elements[index])?.expression) === value;
  if (elements.some((element) => object(element)?.spread)) return false;
  if (words.length === 4 && exact(0, "unzip") && exact(1, "-p")) return true;
  if (words.length === 4 && exact(0, "zip") && exact(1, "-q")) return true;
  return (
    words.length === 5 &&
    ["gh", "auth", "token", "--hostname", "github.com"].every((word, index) => exact(index, word))
  );
}

export function gitFilesDataSpread(elements: unknown[]): boolean {
  return (
    elements.length === 4 &&
    literal(object(elements[0])?.expression) === "git" &&
    literal(object(elements[1])?.expression) === "ls-files" &&
    Boolean(object(elements[2])?.spread) &&
    literal(object(elements[3])?.expression) === "-z" &&
    [0, 1, 3].every((index) => !object(elements[index])?.spread)
  );
}

export function literalChildSource(elements: unknown[], words: string[]): string | undefined {
  if (!["bun", "node", "python", "python3", "bash", "sh"].includes(words[0] ?? ""))
    return undefined;
  if (words[1] === "node_modules/playwright/cli.js") return undefined;
  const index = words[0] === "bun" && words[1] === "run" ? 2 : 1;
  if (elements.slice(0, index + 1).some((element) => object(element)?.spread)) return undefined;
  const child = words[index];
  return child && !child.startsWith("-") && isCode(child) ? child : undefined;
}

export function externalShellControls(command: string): boolean {
  // 既存tokenizerが引用dataとして読む部分だけ除き、外部tool後の未追跡実行を拒否する。
  const unquoted = command.replace(SHELL_WORD_PATTERN, (word) => {
    if (word.startsWith("'")) return "";
    if (word.startsWith('"') && !/[$`]/.test(word)) return "";
    return word;
  });
  return /[;|&<>\r\n$`]/.test(unquoted);
}

export function shellChildCode(command: string | undefined): string[] {
  if (command === undefined) return ["!unresolved-executable"];
  const words = shellWords(command);
  if (externalCommand(words))
    return externalShellControls(command) ? ["!unresolved-executable"] : [];
  if (!["bun", "node", "python", "python3", "bash", "sh"].includes(words[0] ?? ""))
    return ["!unresolved-executable"];
  return commandCode(words, {}).map((name) => `!execute:${name}`);
}

export function playwrightTestRunnerFiles(words: string[]): string[] | undefined {
  if (
    words.length !== 5 ||
    words[0] !== "node" ||
    words[1] !== "node_modules/playwright/cli.js" ||
    words[2] !== "test" ||
    words[3] !== "--config" ||
    words[4] !== "scripts/html/playwright.config.ts"
  )
    return undefined;
  return [
    "scripts/html/playwright.config.ts",
    "scripts/html/feature-catalog_test.ts",
    "scripts/html/chrome_badge_metrics_test.ts",
    "scripts/html/writing_mode_geometry_browser_test.ts",
    "scripts/html/reference-capture_browser_test.ts",
  ];
}

export function playwrightTestRunnerInputs(words: string[]): string[] | undefined {
  return playwrightTestRunnerFiles(words)?.map((file) => `!execute-local:${file}`);
}

export function macosBrowserRecipeInput(justfile: string, body: string): string | undefined {
  const declaration =
    'MACOS_BROWSER_CONTRACT_RUN := if os() == "macos" { "node node_modules/playwright/cli.js test --config scripts/html/playwright.macos.config.ts" } else { "true" }';
  const assignments = justfile
    .split("\n")
    .filter((line) => /^\s*(?:export\s+)?MACOS_BROWSER_CONTRACT_RUN\s*:?=/.test(line));
  if (
    assignments.length !== 1 ||
    assignments[0] !== declaration ||
    body.trim() !== "{{MACOS_BROWSER_CONTRACT_RUN}}"
  ) {
    return undefined;
  }
  return "scripts/html/playwright.macos.config.ts";
}

export function justCommandChildCode(
  elements: unknown[],
  words: string[],
  bindings: Set<string>,
  staticBindings: ResolvedStaticBindings,
): string[] | undefined {
  if (words[0] !== "just" || words[1] !== "--command") return undefined;
  if (
    elements.some((element) => object(element)?.spread) ||
    literal(object(elements[0])?.expression) !== "just" ||
    literal(object(elements[1])?.expression) !== "--command"
  )
    return ["!unresolved-executable"];
  // Justの環境適用後も、実行されるinterpreterとsourceを通常の規則で追う。
  return childCode(
    { type: "ArrayExpression", elements: elements.slice(2) },
    bindings,
    staticBindings,
  );
}
