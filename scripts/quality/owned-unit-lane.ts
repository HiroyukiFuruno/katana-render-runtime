import { bunRegistered } from "./owned-bun-registration";
import { add, type ContractContext } from "./owned-context";
import { PLAYWRIGHT_MACOS_PRODUCER_TEST, PLAYWRIGHT_TESTS } from "./owned-playwright-paths";
import { playwrightMacosRegistered, playwrightRegistered } from "./owned-playwright-routes";
import { pythonRegistered } from "./owned-python-registration";
import type { OwnedValidationReport } from "./owned-report";

type TestLanguage = keyof OwnedValidationReport["units"];
type Registration = (context: ContractContext, name: string, lane: Set<string>) => boolean;

const registrations: Record<TestLanguage, Registration> = {
  bun: bunRegistered,
  python: pythonRegistered,
  playwright(context, name, lane) {
    if (name === PLAYWRIGHT_MACOS_PRODUCER_TEST) return playwrightMacosRegistered(context, lane);
    return PLAYWRIGHT_TESTS.includes(name) && playwrightRegistered(context, lane);
  },
};

export function unitIssues(context: ContractContext, units: OwnedValidationReport["units"]): void {
  for (const language of ["bun", "python", "playwright"] as const)
    for (const name of units[language]) {
      if (!unitRegistered(context, name, language, context.local))
        add(context, "unit-local-missing", name, language);
      if (!unitRegistered(context, name, language, context.ci))
        add(context, "unit-ci-missing", name, language);
    }
}

export function unitRegistered(
  context: ContractContext,
  name: string,
  language: TestLanguage,
  lane: Set<string>,
): boolean {
  return registrations[language](context, name, lane);
}
