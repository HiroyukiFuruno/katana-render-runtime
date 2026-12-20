import { expect, test } from "bun:test";
import { registeredModules } from "./registered-test-owners";

const owner = "scripts/group_test.ts";
const part = "scripts/group.ts";
const header = 'import {describe} from "bun:test"; import {group} from "./group";';
const definition = 'import {test} from "bun:test"; export function group(){test("case",()=>{});}';
function registered(entry: string, module = definition, tracked = true): boolean {
  const names = new Set(tracked ? [owner, part] : [owner]);
  return registeredModules(
    {
      tracked: names,
      visible: new Set([owner, part]),
      read: (name) => (name === owner ? entry : module),
    },
    owner,
  ).has(part);
}

export function registeredTestCases(): void {
  test.each(["group();", 'describe("suite",()=>{group();});'])(
    "registered case observes %s",
    (body) => {
      expect(registered(header + body)).toBe(true);
    },
  );
  test.each([
    "",
    "if(false)group();",
    "function stale(){group();}",
    'describe("suite",(group)=>{group();});',
    'other("suite",()=>{group();});',
  ])("registered case rejects inactive call %s", (body) => {
    expect(registered(header + body)).toBe(false);
  });
  test("registered case requires tracked function at the imported path", () => {
    expect(registered(`${header}group();`, definition, false)).toBe(false);
    expect(
      registered(`${header}group();`, definition.replace("function group", "function other")),
    ).toBe(false);
    expect(registered(`${header.replace("{group}", "type {group}")}group();`)).toBe(false);
    expect(registered(`${header.replace("./group", "./other")}group();`)).toBe(false);
    expect(
      registered(`${header.replace("bun:test", "fake")}describe("suite",()=>{group();});`),
    ).toBe(false);
  });
  test("registered case accepts only executing side-effect modules", () => {
    expect(
      registered('import "./group";', 'import {test} from "bun:test";test("case",()=>{});'),
    ).toBe(true);
    expect(registered('import "./group";')).toBe(false);
  });
  test("registered case observes only nonempty static test loops", () => {
    const invoke = (source: string) =>
      registered('import "./group";', `import {test} from "bun:test";${source}`);
    expect(invoke('const values=[1];for(const v of values)test("x",()=>{});')).toBe(true);
    expect(invoke('for(const v of [1] as const)test("x",()=>{});')).toBe(true);
    expect(invoke('const values=[];for(const v of values)test("x",()=>{});')).toBe(false);
    expect(invoke('for(const v of unknown)test("x",()=>{});')).toBe(false);
    const mapped = (from: string) =>
      invoke(`const a=${from};const b=a.flatMap(x=>[x]);for(const v of b)test("x",()=>{});`);
    expect(mapped("[1]")).toBe(true);
    expect(mapped("[]")).toBe(false);
    expect(invoke("other();")).toBe(false);
  });
}
