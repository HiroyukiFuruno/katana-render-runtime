import fs from "node:fs";
import path from "node:path";
import { officialMermaidUnusedContext } from "./runtime-unused-contexts";
import type { physicalUnusedSource } from "./runtime-unused-origin";

export const browserRoot = fs.realpathSync(path.resolve(import.meta.dir, "../.."));
export const browserRaw = new Map<string, ReturnType<typeof physicalUnusedSource>>();
export const browserContext = officialMermaidUnusedContext(browserRoot, browserRaw);
const selectedbrowserPrograms = browserContext.programs;
if (!selectedbrowserPrograms) throw new Error("missing browser program metadata");
export const browserPrograms = selectedbrowserPrograms;
