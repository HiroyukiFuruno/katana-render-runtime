import MagicString, { Bundle } from "magic-string";
import {
  type BrowserUnusedOrigin,
  type BrowserUnusedProgram,
  type RawUnusedSource,
  unusedProgramAffixes,
} from "./runtime-unused-origin";

export function browserLintProjection(
  selected: readonly BrowserUnusedProgram[],
  raw: ReadonlyMap<string, RawUnusedSource>,
  label: BrowserUnusedOrigin["projectionLabel"] = "browser",
) {
  const bundle = new Bundle({ separator: label === "node-function" ? "\n" : "\n;\n" });
  for (const [occurrence, program] of selected.entries()) {
    const source = raw.get(program.sourcePath);
    if (!source) throw new Error("missing browser program");
    const rendered = new MagicString(source.code);
    rendered.remove(0, program.start).remove(program.end, source.code.length);
    for (const range of program.removals) rendered.remove(range.start, range.end);
    const { prefix, suffix } = unusedProgramAffixes(program, label, occurrence);
    rendered.prepend(prefix).append(suffix);
    bundle.addSource({ content: rendered, filename: program.sourcePath });
  }
  const code = bundle.toString();
  const map = bundle.generateMap({ hires: true, includeContent: true }).toString();
  return { code, map };
}
