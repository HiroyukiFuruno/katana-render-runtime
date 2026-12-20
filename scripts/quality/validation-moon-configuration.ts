import { z } from "zod";

export const moonRootFixtureConfig = z.object({
  taskOptions: z.record(z.string(), z.unknown()),
  tasks: z.record(
    z.string(),
    z.object({
      command: z.union([z.string(), z.array(z.string())]),
      deps: z.array(z.string()).optional(),
      options: z.unknown().optional(),
      args: z.array(z.string()).optional(),
      inputs: z.unknown().optional(),
      outputs: z.unknown().optional(),
      checks: z.unknown().optional(),
    }),
  ),
});

export type MoonRootFixtureConfig = z.infer<typeof moonRootFixtureConfig>;

export function moonRootFixtureTask(config: MoonRootFixtureConfig, name: string) {
  const task = config.tasks[name];
  if (!task) throw new Error(`expected fixture Moon task ${name}`);
  return task;
}
