import fs from "node:fs";
import path from "node:path";

export function justRecipes(source: string): Map<string, string> {
  const result = new Map<string, string>();
  let current = "";
  for (const line of source.split("\n")) {
    const header = /^([\w-]+)(?:\s+[^:]*)?:(?![=])\s*(.*)$/.exec(line);
    if (header?.[1]) {
      current = header[1];
      result.set(current, header[2] ? `just ${header[2]}` : "");
    } else if (/^\s+\S/.test(line) && current)
      result.set(current, `${result.get(current)}\n${line}`);
    else if (/^\S/.test(line) && !line.startsWith("#")) current = "";
  }
  return result;
}

type JustfileReader = (name: string) => string | undefined;
const JUSTFILE_IMPORT = /^import '(scripts\/just\/[a-z][a-z0-9]*(?:-[a-z0-9]+)*\.just)'$/u;
const DIRECTIVE = /^\s*import(?:\?|\s|$)/u;

// 監査対象のレシピを実行せず、明示的に列挙した一階層だけをたどる。
export function readJustfile(read: JustfileReader): string {
  const root = read("Justfile");
  if (root === undefined) throw new Error("unreadable Justfile");
  const seen = new Set<string>();
  return root
    .split("\n")
    .map((line) => {
      if (!DIRECTIVE.test(line)) return line;
      const name = JUSTFILE_IMPORT.exec(line)?.[1];
      if (!name || seen.has(name)) throw new Error("invalid or duplicate Justfile import");
      seen.add(name);
      const part = read(name);
      if (part === undefined || part.split("\n").some((item) => DIRECTIVE.test(item))) {
        throw new Error("missing or nested Justfile import");
      }
      return part;
    })
    .join("\n");
}

export function readRootJustfile(root: string): string {
  const base = fs.realpathSync(root);
  return readJustfile((name) => {
    const file = path.join(base, name);
    if (fs.realpathSync(file) !== file || !fs.statSync(file).isFile()) {
      throw new Error("invalid Justfile source");
    }
    return fs.readFileSync(file, "utf8");
  });
}

export const SHELL_WORD_PATTERN = /"[^"\n]*"|'[^'\n]*'|[^\s;|&<>]+/g;

export function shellWords(command: string): string[] {
  return (command.match(SHELL_WORD_PATTERN) ?? []).map((word) =>
    /^["']/.test(word) ? word.slice(1, -1) : word,
  );
}
