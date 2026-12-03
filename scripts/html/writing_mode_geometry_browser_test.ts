import { expect, type Page, test } from "playwright/test";

type CharacterBox = { x: number; y: number; width: number; height: number };
type WritingModeGeometry = {
  writingMode: string;
  textOrientation: string;
  characters: CharacterBox[];
};

const cases = [
  { name: "vertical-rl", writingMode: "vertical-rl", columnDirection: "rtl" },
  { name: "vertical-lr", writingMode: "vertical-lr", columnDirection: "ltr" },
] as const;

async function readWritingModeGeometry(page: Page, writingMode: string) {
  await page.setContent(`
    <style>
      #writing-oracle {
        width: 120px;
        height: 82px;
        font: 20px/20px sans-serif;
        text-orientation: upright;
        writing-mode: ${writingMode};
      }
    </style>
    <div id="writing-oracle">天地玄黄宇宙洪荒</div>
  `);
  return page.evaluate((): WritingModeGeometry => {
    const element = document.querySelector<HTMLElement>("#writing-oracle");
    const textNode = element?.firstChild;
    if (!(element && textNode instanceof Text))
      throw new Error("writing oracle text node is missing");
    const range = document.createRange();
    const characters: CharacterBox[] = [];
    for (let index = 0; index < textNode.length; index += 1) {
      range.setStart(textNode, index);
      range.setEnd(textNode, index + 1);
      const box = range.getBoundingClientRect();
      characters.push({ x: box.x, y: box.y, width: box.width, height: box.height });
    }
    const style = getComputedStyle(element);
    return { writingMode: style.writingMode, textOrientation: style.textOrientation, characters };
  });
}

function indexedCharacters(geometry: WritingModeGeometry) {
  const [first, second, , , fifth] = geometry.characters;
  if (!(first && second && fifth)) throw new Error("writing oracle returned too few ranges");
  return { first, second, fifth };
}

test("independent Chrome Range geometry preserves vertical column progression", async ({
  page,
}) => {
  const geometries = new Map<(typeof cases)[number], WritingModeGeometry>();
  for (const testCase of cases) {
    geometries.set(testCase, await readWritingModeGeometry(page, testCase.writingMode));
  }

  for (const testCase of cases) {
    const geometry = geometries.get(testCase);
    if (!geometry) throw new Error(`missing geometry for ${testCase.name}`);
    const { first, second, fifth } = indexedCharacters(geometry);
    expect(geometry.writingMode).toBe(testCase.writingMode);
    expect(geometry.textOrientation).toBe("upright");
    expect(geometry.characters).toHaveLength(8);
    for (const character of geometry.characters) {
      expect(character.width).toBeGreaterThan(0);
      expect(character.height).toBeGreaterThan(0);
    }
    expect(Math.abs(second.x - first.x)).toBeLessThan(0.5);
    expect(second.y - first.y).toBeCloseTo(20, 0);
    expect(Math.abs(fifth.x - first.x)).toBeGreaterThan(10);
    expect(fifth.y).toBeCloseTo(first.y, 0);
    if (testCase.columnDirection === "rtl") expect(fifth.x).toBeLessThan(first.x);
    else expect(fifth.x).toBeGreaterThan(first.x);
  }

  const horizontal = await readWritingModeGeometry(page, "horizontal-tb");
  const { first, second, fifth } = indexedCharacters(horizontal);
  expect(horizontal.writingMode).toBe("horizontal-tb");
  expect(horizontal.characters).toHaveLength(8);
  expect(second.x - first.x).toBeCloseTo(20, 0);
  expect(Math.abs(second.y - first.y)).toBeLessThan(0.5);
  expect(fifth.y).toBeCloseTo(first.y, 0);
});
