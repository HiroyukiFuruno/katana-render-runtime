import { expect, test } from "bun:test";
import fs from "node:fs";
import {
  errorResponseOperation,
  mathJaxOriginalBody,
  mathJaxRuntime,
} from "./bundle-mathjax-fixture";

type StackEvent = string | { read: number; receiver?: boolean; boxed?: string };
type ErrorFactory = (events: StackEvent[], sentinel: object) => unknown;
function stackObservation(operation: (error: unknown) => unknown, factory: ErrorFactory) {
  const events: StackEvent[] = [];
  const sentinel = { marker: "original-throw" };
  try {
    return { kind: "return", value: operation(factory(events, sentinel)), events };
  } catch (error) {
    return {
      kind: "throw",
      exact: error === sentinel,
      name: error instanceof Error ? error.name : null,
      message: error instanceof Error ? error.message : null,
      events,
    };
  }
}
test("MathJax property read annotations preserve real unknown/proxy/getter/primitive error behavior", () => {
  const before = errorResponseOperation(mathJaxOriginalBody());
  const after = errorResponseOperation(fs.readFileSync(mathJaxRuntime, "utf8"));
  const primitiveValues: [string, unknown][] = [
    ["undefined", undefined],
    ["null", null],
    ["false", false],
    ["zero", 0],
    ["NaN", NaN],
    ["empty", ""],
    ["true", true],
    ["number", 42],
    ["bigint", 2n],
    ["symbol", Symbol("error")],
    ["text", "plain"],
  ];
  const stackValues: [string, unknown][] = [
    ["stack undefined", undefined],
    ["stack null", null],
    ["stack zero", 0],
    ["stack false", false],
    ["stack empty", ""],
    ["stack string", "trace"],
    ["stack number", 42],
    ["stack object", { data: 1 }],
    ["stack symbol", Symbol("trace")],
    ["stack bigint", 2n],
  ];
  const cases: [string, ErrorFactory][] = [
    ...primitiveValues.map(([label, value]): [string, ErrorFactory] => [label, () => value]),
    ...stackValues.map(([label, value]): [string, ErrorFactory] => [
      label,
      () => ({ stack: value }),
    ]),
    [
      "getter two reads original receiver",
      (events) => {
        let reads = 0;
        const value = {
          get stack() {
            events.push({ read: ++reads, receiver: this === value });
            return reads === 1 ? "truthy" : 0;
          },
        };
        return value;
      },
    ],
    [
      "getter one read fallback",
      (events) => ({
        get stack() {
          events.push("stack");
          return "";
        },
        toString() {
          events.push("toString");
          return "fallback";
        },
      }),
    ],
    [
      "getter throws original value",
      (events, sentinel) => ({
        get stack() {
          events.push("stack");
          throw sentinel;
        },
      }),
    ],
    [
      "fallback coercion throws original value",
      (events, sentinel) => ({
        get stack() {
          events.push("stack");
          return undefined;
        },
        toString() {
          events.push("toString");
          throw sentinel;
        },
      }),
    ],
    [
      "proxy reads and fallback",
      (events) =>
        new Proxy(
          {},
          {
            get(target, key, receiver) {
              events.push(String(key));
              return Reflect.get(target, key, receiver);
            },
          },
        ),
    ],
    [
      "proxy stack throws",
      (events, sentinel) =>
        new Proxy(
          {},
          {
            get(_target, key) {
              events.push(String(key));
              throw sentinel;
            },
          },
        ),
    ],
  ];
  for (const [label, factory] of cases)
    expect(stackObservation(after, factory), label).toEqual(stackObservation(before, factory));
  const descriptor = Object.getOwnPropertyDescriptor(String.prototype, "stack");
  try {
    let events: StackEvent[] = [];
    let reads = 0;
    Object.defineProperty(String.prototype, "stack", {
      configurable: true,
      get(this: unknown) {
        events.push({ read: ++reads, boxed: Object.prototype.toString.call(this) });
        return reads === 1 ? "truthy" : "second";
      },
    });
    const observe = (operation: (error: unknown) => unknown) => {
      events = [];
      reads = 0;
      return { value: operation("primitive"), events };
    };
    expect(observe(after)).toEqual(observe(before));
  } finally {
    if (descriptor) Object.defineProperty(String.prototype, "stack", descriptor);
    else Reflect.deleteProperty(String.prototype, "stack");
  }
  const originalRead = new Function("error", "return error.stack;");
  const annotatedRead = new Function(
    "error",
    "return /** @type {{readonly stack?: unknown}} */ (error).stack;",
  );
  for (const value of [null, undefined]) {
    expect(() => originalRead(value)).toThrow(TypeError);
    expect(() => annotatedRead(value)).toThrow(TypeError);
  }
  expect(cases.length + 3).toBe(30);
});
