import { expect, test } from "bun:test";
import fs from "node:fs";
import path from "node:path";
import { createContext, runInContext } from "node:vm";
import { root, utilityFiles } from "./bundle-compiler-fixture";

test("実classicScript utilityの属性・入れ子group・paletteを純粋VMで確認する", () => {
  const context = createContext({});
  for (const file of utilityFiles) runInContext(fs.readFileSync(file, "utf8"), context);
  const result: unknown = runInContext(
    `
    const pattern = /<g\\b[^>]*>/g;
    const calls = [];
    const rewritten = katanaRewriteBalancedGroups("a<g><g>x</g></g>b<g>y</g>c", pattern,
      group => { calls.push(group); return "[" + group + "]"; });
    ({
      translated: katanaSimpleSvgTranslation("translate(2, -3.5)"),
      translatedX: katanaSimpleSvgTranslation("translate(2)"),
      untranslated: katanaSimpleSvgTranslation(""),
      nonFinite: katanaSimpleSvgTranslation("translate(1e999, 3)"),
      invalidTranslation: katanaSimpleSvgTranslation("translate(--, 3)"),
      compositeTransform: katanaSimpleSvgTranslation("translate(2) scale(2)"),
      translatedBounds: katanaTransformSvgBounds([1, 2, 3, 4], "translate(2, -3.5)"),
      number: katanaAttrNumber('<rect x="2.5" missing="no">', "x"),
      invalidNumber: katanaAttrNumber('<rect x="no">', "x"),
      missingNumber: katanaAttrNumber("", "x"),
      text: katanaAttrText('<rect title="text">', "title"),
      missingText: katanaAttrText("", "title"),
      rewritten, calls, lastIndex: pattern.lastIndex,
      unclosed: katanaRewriteBalancedGroups("a<g>x", /<g>/g, group => "[" + group + "]"),
      mapSizes: KATANA_DRAWIO_SHAPE_COLOR_MAPS.map(map => map.size),
      fill: KATANA_DRAWIO_SHAPE_COLOR_MAPS[1].get("fill|#000000"),
      stroke: KATANA_DRAWIO_SHAPE_COLOR_MAPS[1].get("stroke|#5e5e5e"),
      absent: KATANA_DRAWIO_SHAPE_COLOR_MAPS[0].get("fill|#000000"),
      sharedPalette: KATANA_DRAWIO_SHAPE_COLOR_MAPS[1] === KATANA_DRAWIO_AWS3D_DARK_COLOR,
    });
  `,
    context,
  );
  expect(result).toEqual({
    translated: [2, -3.5],
    translatedX: [2, 0],
    untranslated: null,
    nonFinite: null,
    invalidTranslation: null,
    compositeTransform: null,
    translatedBounds: [3, -1.5, 5, 0.5],
    number: 2.5,
    invalidNumber: null,
    missingNumber: null,
    text: "text",
    missingText: null,
    rewritten: "a[<g><g>x</g></g>]b[<g>y</g>]c",
    calls: ["<g><g>x</g></g>", "<g>y</g>"],
    lastIndex: 0,
    unclosed: "a<g>x",
    mapSizes: [0, 8],
    fill: "#ededed",
    stroke: "#9c9c9c",
    absent: undefined,
    sharedPalette: true,
  });
});

test("実browser globalsのstorage clearは全keyを削除しgetterを空状態へ戻す", () => {
  const source = path.join(
    root,
    "crates/katana-render-runtime/src/markdown/mermaid_renderer/js_runtime/browser_globals.js",
  );
  const storageCases = [
    {
      entries: [
        ["first", "one"],
        ["second", "two"],
      ],
      before: [2, "first", "one"],
    },
    { entries: [["only", "value"]], before: [1, "only", "value"] },
    { entries: [], before: [0, null, null] },
  ];
  for (const storageCase of storageCases) {
    const context = createContext({ storageEntries: storageCase.entries });
    runInContext(fs.readFileSync(source, "utf8"), context);
    const result: unknown = runInContext(
      `for (const [key, value] of storageEntries) localStorage.setItem(key, value);
       const before = [localStorage.length, localStorage.key(0), localStorage.getItem(storageEntries[0]?.[0] ?? "")];
       localStorage.clear();
       JSON.stringify({ before, after: [localStorage.length, localStorage.key(0), localStorage.getItem("first"), localStorage.getItem("only")] });`,
      context,
    );
    expect(result).toBe(
      JSON.stringify({ before: storageCase.before, after: [0, null, null, null] }),
    );
  }
});

test("実Bezierとpath bounds utilityは極値と座標group stateを保持する", () => {
  const runtimeDirectory = path.join(
    root,
    "crates/katana-render-runtime/src/markdown/mermaid_renderer/js_runtime",
  );
  const pathCases = [
    {
      tokens: "1 2 3 4 5 6",
      initialX: 0,
      initialY: 0,
      relative: false,
      pointCount: 3,
      points: [1, 2, 3, 4, 5, 6],
      state: [6, 5, 6],
    },
    {
      tokens: "1 2 3 4",
      initialX: 10,
      initialY: 20,
      relative: true,
      pointCount: 2,
      points: [11, 22, 13, 24],
      state: [4, 13, 24],
    },
  ];
  for (const pathCase of pathCases) {
    const caseContext = createContext({ pathCase });
    for (const name of ["svg_path_bezier_bounds.js", "svg_path_bounds.js"]) {
      runInContext(fs.readFileSync(path.join(runtimeDirectory, name), "utf8"), caseContext);
    }
    const result: unknown = runInContext(
      `(() => {
         const parser = katanaPathParser("M0 0 C100 0 100 100 0 100");
         while (parser.index < parser.tokens.length) katanaReadPathCommand(parser);
         const groups = katanaPathParser(pathCase.tokens);
         groups.x = pathCase.initialX;
         groups.y = pathCase.initialY;
         katanaReadPathPointGroup(groups, pathCase.relative, pathCase.pointCount);
         return JSON.stringify({
           box: katanaNumberPairsBox(parser.points),
           points: parser.points,
           groupPoints: groups.points,
           groupState: [groups.index, groups.x, groups.y],
         });
       })()`,
      caseContext,
    );
    expect(result).toBe(
      JSON.stringify({
        box: [0, 0, 75, 100],
        points: [0, 0, 75, 50, 0, 100],
        groupPoints: pathCase.points,
        groupState: pathCase.state,
      }),
    );
  }
});

test("実pie legendの色補正はroot属性と図形geometryを保持する", () => {
  const source = path.join(
    root,
    "crates/katana-render-runtime/src/markdown/mermaid_renderer/js_runtime/svg_visual_fixes.js",
  );
  const context = createContext({});
  runInContext(fs.readFileSync(source, "utf8"), context);
  const cases = [
    { label: "Dogs", fill: "#111111" },
    { label: "Long label", fill: "#222222" },
    { label: "日本語の凡例", fill: "#333333" },
  ];
  for (const { label, fill } of cases) {
    const svg = `<svg width="100%" viewBox="0 0 546.96875 450" aria-roledescription="pie"><path fill="${fill}" class="pieCircle" d="M0 0 L186 0"/><g class="legend"><rect style="fill: old; stroke: old;"></rect><text>${label}</text></g></svg>`;
    const result: unknown = runInContext(`katanaNormalizePieSvg(${JSON.stringify(svg)})`, context);
    expect(result).toBe(
      `<svg width="100%" viewBox="0 0 546.96875 450" aria-roledescription="pie"><path fill="${fill}" class="pieCircle" d="M0 0 L186 0"/><g class="legend"><rect style="fill: ${fill}; stroke: ${fill};"></rect><text>${label}</text></g></svg>`,
    );
  }
});
