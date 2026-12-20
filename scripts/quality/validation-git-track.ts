import { execFileSync } from "node:child_process";

export function track(root: string): void {
  execFileSync("git", ["add", "--", "."], { cwd: root });
}
