import { expect, test } from "bun:test";
import { fixture } from "./runtime-unused-semantic-adapter_test_support";

for (const consumer of ["", "function shadow(candidate) { return candidate(); }", "candidate = 3;"])
  test(`real semantic references keep declaration-only candidate: ${consumer || "deleted consumer"}`, () => {
    const result = fixture(consumer).run();
    expect(result.dispositions[0]?.provenLive).toBe(false);
    expect(result.dispositions[0]?.deadProved).toBe(false);
  });

test("self-recursion does not prove external use", () => {
  expect(
    fixture("", "function candidate() { return candidate(); }").run().dispositions[0]?.provenLive,
  ).toBe(false);
});

const expressionCases: readonly [string, string, string][] = [
  ["typeof direct operand", "typeof candidate;", "const candidate = 1;"],
  ["const array direct element", "const selected = [candidate];", "const candidate = 1;"],
  ["class constructor", "new candidate();", "class candidate {}"],
  ["conditional condition", "const selected = candidate ? 1 : 2;", "const candidate = true;"],
  ["conditional branch", "const selected = true ? candidate : null;", "const candidate = 1;"],
  ["property receiver", "const selected = candidate.value;", "const candidate = { value: 1 };"],
  ["element receiver", "const selected = candidate[0];", "const candidate = [1];"],
  ["property mutation receiver", "candidate.value = 2;", "const candidate = { value: 1 };"],
  ["element mutation receiver", "candidate[0] = 2;", "const candidate = [1];"],
  ["element mutation index", "const object = {}; object[candidate] = 1;", "const candidate = 0;"],
  ["constructor argument", "new Box(candidate);", "const candidate = 1;"],
];
for (const [name, consumer, producer] of expressionCases)
  test(`real bounded expression read: ${name}`, () => {
    const item = fixture(consumer, producer),
      binding = item.manifest.candidates[0]?.bindings[0];
    if (!binding) throw new Error("missing expression regression binding");
    binding.reads.push(item.binding(item.context.origin.assembled.lastIndexOf("candidate")));
    const result = item.run();
    expect(result.dispositions[0]?.provenLive).toBe(true);
    expect(result.dispositions[0]?.bindings[0]?.readCount).toBe(1);
  });

for (const [name, consumer, producer] of [
  ["typeof self only", "", "function candidate() { return typeof candidate; }"],
  [
    "array self only",
    "",
    "function candidate() { const selected = [candidate]; return selected; }",
  ],
  [
    "typeof local shadow",
    "function shadow(candidate) { return typeof candidate; }",
    "const candidate = 1;",
  ],
  [
    "array local shadow",
    "function shadow(candidate) { const selected = [candidate]; return selected; }",
    "const candidate = 1;",
  ],
  ["class self only", "", "class candidate { static create() { return new candidate(); } }"],
  [
    "constructor local shadow",
    "function shadow(candidate) { return new candidate(); }",
    "class candidate {}",
  ],
  [
    "same-name property",
    "const object = { candidate: 1 }; object.candidate;",
    "const candidate = 1;",
  ],
  [
    "conditional local shadow",
    "function shadow(candidate) { return candidate ? 1 : 2; }",
    "const candidate = true;",
  ],
] as const)
  test(`real expression has no global read: ${name}`, () => {
    const result = fixture(consumer, producer).run();
    expect(result.dispositions[0]?.provenLive).toBe(false);
    expect(result.dispositions[0]?.deadProved).toBe(false);
  });

test("unregistered void expression remains a strict semantic failure", () => {
  expect(() => fixture("void candidate;").run()).toThrow();
});

for (const [name, consumer] of [
  ["array assignment target", "[candidate] = [1];"],
  ["for-of array target", "for ([candidate] of [[1]]) {}"],
  ["spread element", "const selected = [...candidate];"],
  ["parenthesized typeof operand", "typeof (candidate);"],
  ["nonconst array initializer", "let selected = [candidate];"],
] as const)
  test(`unbounded browser read fails closed: ${name}`, () => {
    expect(() => fixture(consumer, "let candidate = 0;").run()).toThrow();
  });
