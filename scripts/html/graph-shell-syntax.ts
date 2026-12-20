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

export const SHELL_WORD_PATTERN = /"[^"\n]*"|'[^'\n]*'|[^\s;|&<>]+/g;

export function shellWords(command: string): string[] {
  return (command.match(SHELL_WORD_PATTERN) ?? []).map((word) =>
    /^["']/.test(word) ? word.slice(1, -1) : word,
  );
}
