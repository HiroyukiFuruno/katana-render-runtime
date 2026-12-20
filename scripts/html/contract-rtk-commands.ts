import { expect, test } from "bun:test";
import { sourceCode } from "./harness-contract-graph";

export function contractRtkCommands(): void {
  test("literal RTK proxy retains pinned TypeScript classification", () => {
    const source = 'Bun.spawnSync(["rtk", "proxy", "bunx", "--no-install", "tsc", "--version"]);';
    expect(sourceCode(source)).not.toContain("!unresolved-executable");
  });

  test.each([
    ["unknown proxy", 'Bun.spawnSync(["rtk", "other", "bunx", "--no-install", "tsc"]);'],
    ["unknown tool", 'Bun.spawnSync(["rtk", "proxy", "other-tool"]);'],
    [
      "unknown package",
      'Bun.spawnSync(["rtk", "proxy", "bunx", "--no-install", "other-package"]);',
    ],
    ["unknown head", 'Bun.spawnSync([getRtk(), "proxy", "bunx", "--no-install", "tsc"]);'],
    ["head spread", 'Bun.spawnSync([...wrappers, "bunx", "--no-install", "tsc"]);'],
    ["tail spread", 'Bun.spawnSync(["rtk", "proxy", "bunx", "--no-install", "tsc", ...args]);'],
    [
      "compound wrappers",
      'Bun.spawnSync(["rtk", "proxy", "rtk", "proxy", "bunx", "--no-install", "tsc"]);',
    ],
    ["computed proxy", 'Bun.spawnSync(["rtk", getProxy(), "bunx", "--no-install", "tsc"]);'],
    ["missing target", 'Bun.spawnSync(["rtk", "proxy"]);'],
    ["unknown argv", 'import { spawnSync } from "node:child_process"; spawnSync("rtk", args);'],
    [
      "nonliteral wrapper",
      'const wrapper = "rtk"; Bun.spawnSync([wrapper, "proxy", "bunx", "--no-install", "tsc"]);',
    ],
    [
      "shell wrapper",
      'import { execSync } from "node:child_process"; execSync("rtk proxy bunx --no-install tsc && unknown-tool");',
    ],
  ])("finite RTK wrapper rejects %s", (_name, source) => {
    expect(sourceCode(source)).toContain("!unresolved-executable");
  });

  test.each([
    ["semicolon", "bunx --no-install biome check scripts; bun scripts/hidden.ts"],
    ["and", "bunx --no-install biome check scripts && python3 scripts/hidden.py"],
    ["or", "git status --short || bun scripts/hidden.ts"],
    ["pipe", "git status --short | bun scripts/hidden.ts"],
    ["background", "git status --short & bun scripts/hidden.ts"],
    ["newline", "git status --short\nbun scripts/hidden.ts"],
    ["CRLF", "git status --short\r\nbun scripts/hidden.ts"],
    ["redirect", "git status --short > tmp/output.txt"],
    ["escaped quote", 'git status \\"; bun scripts/hidden.ts #\\"'],
    ["substitution", 'git status "$(bun scripts/hidden.ts)"'],
    ["backtick", 'git status "`bun scripts/hidden.ts`"'],
  ])("external shell command rejects %s before losing owned followup edges", (_name, command) => {
    const source = `import { execSync } from "node:child_process"; execSync(${JSON.stringify(command)});`;
    expect(sourceCode(source)).toContain("!unresolved-executable");
  });

  test.each([
    "git log '--format=semi;and&&or||pipe|redirect<>'",
    'bunx --no-install biome check "semi;and&&or||pipe|redirect<>"',
    "git status --short",
  ])("external shell literal quoted data remains data: %s", (command) => {
    expect(
      sourceCode(
        `import { execSync } from "node:child_process"; execSync(${JSON.stringify(command)});`,
      ),
    ).not.toContain("!unresolved-executable");
  });

  test.each([";", "&&", "||", "|", "\n"])(
    "existing owned interpreter shell chain retains managed edges: %s",
    (operator) => {
      const command = `bun scripts/main.ts ${operator} python3 scripts/hidden.py`;
      const references = sourceCode(
        `import { execSync } from "node:child_process"; execSync(${JSON.stringify(command)});`,
      );
      expect(references).toContain("!execute:scripts/main.ts");
      expect(references).toContain("!execute:scripts/hidden.py");
      expect(references).not.toContain("!unresolved-executable");
    },
  );

  test.each([
    [
      "unzip member",
      'import { spawnSync } from "node:child_process"; spawnSync("unzip", ["-p", archive, member]);',
    ],
    [
      "zip fixture",
      'import { spawnSync } from "node:child_process"; spawnSync("zip", ["-q", archive, "js/viewer.min.js"]);',
    ],
    [
      "GitHub token data query",
      'Bun.spawnSync(["gh", "auth", "token", "--hostname", "github.com"]);',
    ],
    [
      "Git inventory flags",
      'import { execFileSync } from "node:child_process"; execFileSync("git", ["ls-files", ...flags, "-z"]);',
    ],
  ])("finite external data command accepts %s", (_name, source) => {
    expect(sourceCode(source)).not.toContain("!unresolved-executable");
  });

  test.each([
    ["unknown command", 'Bun.spawnSync([tool, "-p", archive, member]);'],
    ["unzip operation", 'Bun.spawnSync(["unzip", "-x", archive, member]);'],
    ["unzip prefix spread", 'Bun.spawnSync(["unzip", ...prefix, archive, member]);'],
    ["unzip extra", 'Bun.spawnSync(["unzip", "-p", archive, member, extra]);'],
    ["zip spread", 'Bun.spawnSync(["zip", "-q", ...data]);'],
    ["GitHub unknown host", 'Bun.spawnSync(["gh", "auth", "token", "--hostname", host]);'],
    ["GitHub extra", 'Bun.spawnSync(["gh", "auth", "token", "--hostname", "github.com", extra]);'],
    ["Git prefix spread", 'Bun.spawnSync(["git", ...prefix, "-z"]);'],
    ["Git unknown subcommand", 'Bun.spawnSync(["git", command, ...flags, "-z"]);'],
    ["Git noninventory spread", 'Bun.spawnSync(["git", "status", ...flags, "-z"]);'],
    ["Git missing suffix", 'Bun.spawnSync(["git", "ls-files", ...flags]);'],
  ])("finite external data command rejects %s", (_name, source) => {
    expect(sourceCode(source)).toContain("!unresolved-executable");
  });

  test.each([
    ["Bun.spawnSync([process.execPath, script, ...args]);", "!execute-local:duplication-check.ts"],
    ['Bun.spawnSync(["bun", script, ...args]);', "!execute-local:duplication-check.ts"],
    [
      'Bun.spawnSync(["bun", "scripts/runtime-assets/update.ts", ...args]);',
      "!execute:scripts/runtime-assets/update.ts",
    ],
    [
      'Bun.spawn(["bun", "run", "scripts/runtime-assets/update.ts", ...args.slice(2)]);',
      "!execute:scripts/runtime-assets/update.ts",
    ],
  ])("selected managed source retains its edge before data spread: %s", (call, expected) => {
    const source = `import path from "node:path"; function run(args: string[]) { const script = path.join(import.meta.dir, "duplication-check.ts"); ${call} }`;
    const references = sourceCode(source);
    expect(references).toContain(expected);
    expect(references).not.toContain("!unresolved-executable");
  });
}
