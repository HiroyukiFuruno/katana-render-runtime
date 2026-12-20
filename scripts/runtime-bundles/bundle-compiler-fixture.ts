import { spawnSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
export const root = path.resolve(import.meta.dir, "../..");
export const utilityFiles = [
  "crates/katana-render-runtime/src/markdown/mermaid_renderer/js_runtime/svg_transform_bounds.js",
  "crates/katana-render-runtime/src/markdown/mermaid_renderer/js_runtime/svg_bounds_attrs.js",
  "crates/katana-render-runtime/src/markdown/mermaid_renderer/js_runtime/svg_group_utils.js",
  "crates/katana-render-runtime/src/markdown/drawio_renderer/js_runtime/drawio_svg_shape_colors.js",
].map((file) => path.join(root, file));
export const utilityConfig = path.join(
  root,
  "scripts/quality/tsconfig-owned-native-pure-utilities.json",
);

export function compilerVersion(): string {
  const metadata: unknown = JSON.parse(
    fs.readFileSync(path.join(root, "node_modules/typescript/package.json"), "utf8"),
  );
  if (typeof metadata !== "object" || metadata === null || !("version" in metadata)) {
    throw new Error("TypeScript package version is missing");
  }
  if (typeof metadata.version !== "string") throw new Error("TypeScript version must be a string");
  return metadata.version;
}

export function compileStrictProject(project: string) {
  return spawnSync(
    "bunx",
    ["--no-install", "tsc", "--noEmit", "--pretty", "false", "-p", project],
    { cwd: root, encoding: "utf8" },
  );
}
