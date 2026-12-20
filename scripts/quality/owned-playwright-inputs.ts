import fs from "node:fs";
import { parseSync } from "@swc/core";
import type { ContractContext } from "./owned-context";
import { playwrightConfigVerified, playwrightTestSourceVerified } from "./owned-playwright-config";
import {
  PLAYWRIGHT_CONFIG,
  PLAYWRIGHT_CONFIG_HELPER,
  PLAYWRIGHT_CONFIG_HELPER_AST,
  PLAYWRIGHT_MACOS_CONFIG,
  PLAYWRIGHT_MACOS_CONFIG_AST,
  PLAYWRIGHT_MACOS_PRODUCER_TEST,
  PLAYWRIGHT_TESTS,
} from "./owned-playwright-paths";
import { strictInputAst } from "./owned-strict-ast";
import { safeFile } from "./owned-type-projects";

export function playwrightInputsVerified(context: ContractContext): boolean {
  try {
    return (
      [PLAYWRIGHT_CONFIG, PLAYWRIGHT_CONFIG_HELPER, ...PLAYWRIGHT_TESTS].every(
        (name) =>
          context.visible.has(name) &&
          context.tracked.has(name) &&
          fs.existsSync(safeFile(context.root, name)),
      ) &&
      playwrightConfigVerified(context) &&
      PLAYWRIGHT_TESTS.every((name) => playwrightTestSourceVerified(name, context.read(name)))
    );
  } catch {
    return false;
  }
}

export function playwrightMacosInputsVerified(context: ContractContext): boolean {
  try {
    return (
      [PLAYWRIGHT_MACOS_CONFIG, PLAYWRIGHT_CONFIG_HELPER, PLAYWRIGHT_MACOS_PRODUCER_TEST].every(
        (name) =>
          context.visible.has(name) &&
          context.tracked.has(name) &&
          fs.existsSync(safeFile(context.root, name)),
      ) &&
      strictInputAst(parseSync(context.read(PLAYWRIGHT_MACOS_CONFIG), { syntax: "typescript" })) ===
        PLAYWRIGHT_MACOS_CONFIG_AST &&
      strictInputAst(
        parseSync(context.read(PLAYWRIGHT_CONFIG_HELPER), { syntax: "typescript" }),
      ) === PLAYWRIGHT_CONFIG_HELPER_AST &&
      playwrightTestSourceVerified(
        PLAYWRIGHT_MACOS_PRODUCER_TEST,
        context.read(PLAYWRIGHT_MACOS_PRODUCER_TEST),
      )
    );
  } catch {
    return false;
  }
}
