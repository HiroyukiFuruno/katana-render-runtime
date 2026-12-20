import { expect, test } from "bun:test";
import { spawnSync } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import {
  compilerVersion,
  compileStrictProject,
  root,
  utilityConfig,
  utilityFiles,
} from "./bundle-compiler-fixture";

test("実utility sourceとstrict設定に束縛したcompilerが誤入力とDOMを拒否する", () => {
  const version = spawnSync("bunx", ["--no-install", "tsc", "--version"], {
    cwd: root,
    encoding: "utf8",
  });
  expect(version.error).toBeUndefined();
  expect(version.status).toBe(0);
  expect(version.stdout.trim()).toBe(`Version ${compilerVersion()}`);
  const configBefore = fs.readFileSync(utilityConfig);
  const sourceBefore = utilityFiles.map((file) => fs.readFileSync(file));
  const config: unknown = JSON.parse(configBefore.toString("utf8"));
  expect(config).toMatchObject({
    compilerOptions: {
      lib: ["ES2024"],
      types: [],
      allowJs: true,
      checkJs: true,
      strict: true,
      noImplicitAny: true,
      strictNullChecks: true,
      noUncheckedIndexedAccess: true,
      exactOptionalPropertyTypes: true,
      useUnknownInCatchVariables: true,
      noUnusedLocals: true,
      noUnusedParameters: true,
    },
    files: utilityFiles.map((file) => path.relative(path.dirname(utilityConfig), file)),
  });
  const inputs = [
    {
      valid: true,
      diagnostic: "",
      source:
        'katanaAttrNumber("", "x"); (katanaSimpleSvgTranslation("translate(2)")?.[0] ?? 0).toFixed(); katanaRewriteBalancedGroups("<g></g>", /<g>/g, group => group); KATANA_DRAWIO_SHAPE_COLOR_MAPS[1].set("fill|#000000", "#ededed");',
    },
    { valid: false, diagnostic: "TS2345", source: "katanaSimpleSvgTranslation(17);" },
    {
      valid: false,
      diagnostic: "TS2322",
      source: 'const translation: [number, number] = katanaSimpleSvgTranslation("");',
    },
    {
      valid: false,
      diagnostic: "TS2322",
      source: 'const forced: number = katanaAttrNumber("", "x"); forced.toFixed();',
    },
    {
      valid: false,
      diagnostic: "TS2345",
      source: 'katanaRewriteBalancedGroups("", "pattern", group => group);',
    },
    {
      valid: false,
      diagnostic: "TS2322",
      source: 'katanaRewriteBalancedGroups("", /<g>/g, group => group.length);',
    },
    {
      valid: false,
      diagnostic: "TS2345",
      source: 'KATANA_DRAWIO_SHAPE_COLOR_MAPS[0].set("fill|#000000", 17);',
    },
    {
      valid: false,
      diagnostic: "TS2493",
      source: 'KATANA_DRAWIO_SHAPE_COLOR_MAPS[2].get("fill|#000000");',
    },
    {
      valid: false,
      diagnostic: "TS2322",
      source:
        'const state: KatanaBalancedGroupDepthState = { depth: 0, end: "-1" }; katanaCaptureGroupEnd(state, /g/);',
    },
    { valid: false, diagnostic: "TS2304", source: "document.body; window.location;" },
  ];
  const directory = fs.mkdtempSync(path.join(os.tmpdir(), "krr-native-utility-types-"));
  try {
    const input = path.join(directory, "input.ts");
    const project = path.join(directory, "tsconfig.json");
    fs.writeFileSync(
      project,
      JSON.stringify({ extends: utilityConfig, files: [...utilityFiles, input] }),
    );
    for (const { valid, source, diagnostic } of inputs) {
      fs.writeFileSync(input, source);
      const result = compileStrictProject(project);
      expect(result.error).toBeUndefined();
      expect(result.status, source).toBe(valid ? 0 : 2);
      if (!valid) {
        expect(result.stdout, source).toContain("input.ts(");
        expect(result.stdout, source).toContain(diagnostic);
      }
    }
  } finally {
    fs.rmSync(directory, { recursive: true });
  }
  expect(fs.readFileSync(utilityConfig)).toEqual(configBefore);
  for (const [index, file] of utilityFiles.entries()) {
    const before = sourceBefore[index];
    if (before === undefined) throw new Error("Missing utility source snapshot");
    expect(fs.readFileSync(file)).toEqual(before);
  }
}, 30000);
