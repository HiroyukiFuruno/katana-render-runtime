import { expect, test } from "bun:test";
import { readFileSync } from "node:fs";

/** @typedef {{getAttribute(name: string): string | null, loaded?: boolean}} LoadElement */
/** @typedef {[object, string, ((this: object, event: Event) => void) | null]} LoadHandler */

// 未使用コード検査はこの呼び出しと実行対象の二つの関数を照合する。
// DOM の要素・イベントごとの回帰は katana-render-html 側で実行する。
const source = readFileSync(new URL("./dom_bootstrap.js", import.meta.url), "utf8");
const bodyLoadHandler = source.match(
  /^const __krrInstallBodyLoadHandler = \(body, source\) => \{[\s\S]*?^\};/m,
)?.[0];
const staticBodyLoadHandler = source.match(
  /^globalThis\.__krrInstallStaticBodyLoadHandler = \(parserSource, laterToken = false\) => \{[\s\S]*?^\};/m,
)?.[0];

const installStaticLoadHandler = (
  /** @type {LoadElement | null} */ body,
  /** @type {LoadElement | null} */ frameset,
) => {
  const pageGlobal = {};
  /** @type {{loaded?: boolean}} */
  const window = {};
  const document = {
    body,
    querySelector(/** @type {string} */ selector) {
      expect(selector).toBe("html > frameset");
      return frameset;
    },
  };
  /** @type {LoadHandler[]} */
  const eventHandlers = [];
  const install = new Function(
    "globalThis",
    "window",
    "document",
    "__krrLifecyclePropertyOverrides",
    "__krrStoreEventHandler",
    `${bodyLoadHandler}\n${staticBodyLoadHandler}\nreturn globalThis.__krrInstallStaticBodyLoadHandler;`,
  )(
    pageGlobal,
    window,
    document,
    new Map([[pageGlobal, new Map([["load", true]])]]),
    (
      /** @type {[object, string, ((this: object, event: Event) => void) | null]} */ ...arguments_
    ) => eventHandlers.push(arguments_),
  );

  install();
  return { eventHandlers, window };
};

test("KRRの解析対象にしたコンストラクタから実際にコールバックへ到達する", () => {
  /** @type {LoadElement} */
  const target = {
    getAttribute: (key) => (key === "onload" ? "this.loaded = event.type === 'load'" : null),
  };
  const { eventHandlers, window } = installStaticLoadHandler(target, null);
  const [registration] = eventHandlers;
  if (!registration || !registration[2]) throw new Error("missing callback in audited code");
  const [receiver, eventName, callback] = registration;
  expect(receiver).toBe(window);
  callback.call(window, new Event(eventName));
  expect(target.loaded).toBe(true);
});
