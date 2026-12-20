import { terminalBindingCases } from "./contract-terminal-bindings";
import { terminalStatusCases } from "./contract-terminal-status";

export const terminalValidationCases = [...terminalStatusCases, ...terminalBindingCases];
