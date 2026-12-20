import path from "node:path";
import {
  externalDataCommand,
  externalShellControls,
  gitFilesDataSpread,
  literalChildSource,
  ownRuntime,
  playwrightTestRunnerFiles,
  playwrightTestRunnerInputs,
  relativeChildCode,
  runtimeBundleMetadataProbe,
} from "./graph-child-process";
import { isCode, literal, object, staticString } from "./graph-foundation";
import { externalCommand } from "./graph-rtk-process";
import { shellWords } from "./graph-shell-syntax";
import type { ResolvedStaticBindings } from "./graph-static-bindings";

export class CommandTraversal {
  constructor(private readonly sourceCode: (source: string) => string[]) {}

  private shellChildCode(command: string | undefined): string[] {
    if (command === undefined) return ["!unresolved-executable"];
    const words = shellWords(command);
    if (externalCommand(words))
      return externalShellControls(command) ? ["!unresolved-executable"] : [];
    if (!["bun", "node", "python", "python3", "bash", "sh"].includes(words[0] ?? ""))
      return ["!unresolved-executable"];
    return this.commandCode(words, {}).map((name) => `!execute:${name}`);
  }

  private justCommandChildCode(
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
    return this.childCode(
      { type: "ArrayExpression", elements: elements.slice(2) },
      bindings,
      staticBindings,
    );
  }

  private evalChildCode(elements: unknown[], words: string[]): string[] {
    if (elements.length !== 3 || elements.some((element) => object(element)?.spread) || !words[2])
      return ["!unresolved-executable"];
    return this.commandCode(words, {});
  }

  childCode(
    first: unknown,
    bindings: Set<string>,
    staticBindings: ResolvedStaticBindings,
  ): string[] {
    const array = object(first);
    if (array?.type !== "ArrayExpression") {
      return this.shellChildCode(literal(first));
    }
    const elements = Array.isArray(array.elements) ? array.elements : [];
    const words = elements.map(
      (element) => staticString(object(element)?.expression, staticBindings.strings) ?? "",
    );
    const justCommand = this.justCommandChildCode(elements, words, bindings, staticBindings);
    if (justCommand) return justCommand;
    return this.interpreterArrayChildCode(elements, words, bindings, staticBindings);
  }

  private interpreterArrayChildCode(
    elements: unknown[],
    words: string[],
    bindings: Set<string>,
    staticBindings: ResolvedStaticBindings,
  ): string[] {
    if (ownRuntime(object(elements[0])?.expression)) words[0] = "bun";
    if (!words[0] || object(elements[0])?.spread) return ["!unresolved-executable"];
    if (runtimeBundleMetadataProbe(words, elements)) return [];
    if (words[0] === "node" && /^node_modules\/.+\/moon\.js$/u.test(words[1] ?? ""))
      return ["!unresolved-executable"];
    const relative = relativeChildCode(elements, words, bindings, staticBindings);
    if (relative) return [`!execute-local:${relative}`];
    const child = literalChildSource(elements, words);
    if (child) return [`!execute:${child}`];
    if (gitFilesDataSpread(elements) || externalDataCommand(words, elements)) return [];
    if (elements.some((element) => object(element)?.spread)) return ["!unresolved-executable"];
    if (externalCommand(words, elements)) return [];
    return this.interpreterChildCode(elements, words);
  }

  private interpreterChildCode(elements: unknown[], words: string[]): string[] {
    if (!["bun", "node", "python", "python3", "bash", "sh"].includes(words[0] ?? ""))
      return ["!unresolved-executable"];
    if (words.length === 2 && words[0] === "node" && words[1] === "--version") return [];
    if (words[1] === "-e") return this.evalChildCode(elements, words);
    if (!words[1]) return ["!unresolved-executable"];
    const playwrightInputs = playwrightTestRunnerInputs(words);
    if (playwrightInputs) return playwrightInputs;
    if (words[1] === "node_modules/playwright/cli.js") return ["!unresolved-executable"];
    if (["run", "test"].includes(words[1]) && !words[2]) return ["!unresolved-executable"];
    if (words[1].startsWith("-")) return ["!unresolved-executable"];
    if (!["run", "test"].includes(words[1])) return [`!execute:${words[1]}`];
    const childNames = this.commandCode(words, {});
    return childNames.map((name) => `!execute:${name}`);
  }

  private commandAt(words: string[], index: number, scripts: Record<string, string>): string[] {
    const next = words[index + 1] ?? "";
    const argument = words[index + 2] ?? "";
    if (next === "-e") return this.sourceCode(argument).map((name) => `!child-import:${name}`);
    if (next === "run")
      return scripts[argument] ? this.commandCode(shellWords(scripts[argument]), {}) : [argument];
    if (next === "test")
      return words
        .slice(index + 2)
        .filter((name) => isCode(name) || name.startsWith("scripts/html"));
    return next && !next.startsWith("-") ? [next] : [];
  }

  commandCode(words: string[], scripts: Record<string, string>): string[] {
    // WHY: recipe抽出時のjust接頭辞は、検証済みPlaywright引数が続く場合だけ認識する。
    if (words[0] === "just") {
      const prefixedInputs = playwrightTestRunnerFiles(words.slice(1));
      if (prefixedInputs) return prefixedInputs;
    }
    const playwrightInputs = playwrightTestRunnerFiles(words);
    if (playwrightInputs) return playwrightInputs;
    return words
      .flatMap((word, index) =>
        ["bun", "node", "python", "python3", "bash", "sh"].includes(word)
          ? this.commandAt(words, index, scripts)
          : [],
      )
      .filter(
        (name) =>
          name.startsWith("!child-import:") ||
          isCode(name) ||
          name.startsWith("scripts/html") ||
          name.startsWith("tmp/") ||
          name.startsWith("./tmp/") ||
          path.isAbsolute(name),
      );
  }
}
