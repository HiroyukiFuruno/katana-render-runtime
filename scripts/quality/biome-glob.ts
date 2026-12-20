// Biomeの ! と !! は探索の深さが違う。検査対象の照合では両方とも除外として扱う。
export function matches(name: string, pattern: string): boolean {
  return new Bun.Glob(pattern).match(name) || new Bun.Glob(`${pattern}/**`).match(name);
}
export function included(name: string, patterns: string[]): boolean {
  return (
    patterns.some((pattern) => !pattern.startsWith("!") && matches(name, pattern)) &&
    !patterns.some(
      (pattern) =>
        pattern.startsWith("!") && matches(name, pattern.slice(pattern.startsWith("!!") ? 2 : 1)),
    )
  );
}
