import fs from "node:fs";
import path from "node:path";
import { shellWords } from "../html/harness-contract-graph";
import type { ContractContext } from "./owned-context";
import { pythonRuntimeBindingsVerified } from "./owned-python";
import { safeRelative } from "./owned-type-projects";

function pythonDiscoveryOptions(words: string[]): boolean {
  let failfastSeen = false;
  for (let index = 4; index < words.length; index += 1) {
    if (["-s", "-p"].includes(words[index] ?? "")) index += 1;
    else if (words[index] === "--failfast" && !failfastSeen) failfastSeen = true;
    else if (!["-v", "-q"].includes(words[index] ?? "")) return false;
  }
  return true;
}

const PINNED_PYTHON_DISCOVERY_PREFIX = [
  "uv",
  "run",
  "--no-project",
  "--with-requirements",
  "{{quote(HTML_PERFORMANCE_PYTHON_REQUIREMENTS)}}",
] as const;

export function pythonSelection(
  context: ContractContext,
  command: string[],
  name: string,
): boolean {
  const pinned = PINNED_PYTHON_DISCOVERY_PREFIX.every((word, index) => word === command[index]);
  const words =
    pinned && pythonRuntimeBindingsVerified(context)
      ? command.slice(PINNED_PYTHON_DISCOVERY_PREFIX.length)
      : command;
  if (
    !["python", "python3"].includes(words[0] ?? "") ||
    words[1] !== "-m" ||
    words[2] !== "unittest" ||
    words[3] !== "discover"
  )
    return false;
  if (!pythonDiscoveryOptions(words)) return false;
  const start = words.indexOf("-s");
  const pattern = words.indexOf("-p");
  const directory = start >= 0 ? (words[start + 1] ?? "") : ".";
  const glob = pattern >= 0 ? (words[pattern + 1] ?? "") : "test*.py";
  if (
    (directory !== "." && !safeRelative(directory)) ||
    (directory !== "." && !name.startsWith(`${directory}/`)) ||
    !new Bun.Glob(glob).match(path.posix.basename(name))
  )
    return false;
  const subdirs = path.posix
    .relative(directory, path.posix.dirname(name))
    .split("/")
    .filter(Boolean);
  return subdirs.every((_part, index) =>
    fs.existsSync(
      path.join(context.root, directory, ...subdirs.slice(0, index + 1), "__init__.py"),
    ),
  );
}
const RTK_PROXY_COMMAND_DEFINITIONS = [
  'RTK := env_var_or_default("RTK", `command -v rtk 2> /dev/null || true`)',
  'RTK_PROXY_CMD := if RTK == "" { "" } else { RTK + " proxy " }',
] as const;
export function rtkProxyCommandVerified(source: string): boolean {
  const lines = source.split(/\r?\n/u);
  const [rtkDefinition, proxyDefinition] = RTK_PROXY_COMMAND_DEFINITIONS;
  const rtkLines = lines.filter((line) => /^\s*(?:export\s+)?RTK\s*:=/u.test(line));
  const proxyLines = lines.filter((line) => /^\s*(?:export\s+)?RTK_PROXY_CMD\s*:=/u.test(line));
  return (
    rtkLines.length === 1 &&
    rtkLines[0] === rtkDefinition &&
    proxyLines.length === 1 &&
    proxyLines[0] === proxyDefinition
  );
}
export function unitCommand(line: string, allowRtkProxyCommand = false): string[] {
  if (/[;|&`$<>\\]/.test(line)) return [];
  const words = shellWords(line.trim().replace(/^@/, ""));
  if (words[0] === "rtk" && words[1] === "proxy") return words.slice(2);
  if (words[0] === "{{RTK_CMD}}proxy") return words.slice(1);
  const proxyPrefix = "{{RTK_PROXY_CMD}}";
  const prefixedCommand = words[0]?.startsWith(proxyPrefix)
    ? words[0].slice(proxyPrefix.length)
    : undefined;
  if (allowRtkProxyCommand && prefixedCommand === "python3")
    return [prefixedCommand, ...words.slice(1)];
  return words;
}
export function canonicalBunTestLine(line: string): string | undefined {
  const words = unitCommand(line);
  if (words[0] !== "bun" || words[1] !== "test") return line;
  const rest = words.slice(2);
  for (let index = 0; index < rest.length; index += 1) {
    const word = rest[index] ?? "";
    if (word === "--path-ignore-patterns") {
      const pattern = rest[index + 1];
      if (!pattern || pattern.startsWith("-")) return undefined;
      index += 1;
    } else if (word.startsWith("-")) return undefined;
    else if (!word.startsWith("./") && !path.isAbsolute(word)) return undefined;
  }
  return line;
}
