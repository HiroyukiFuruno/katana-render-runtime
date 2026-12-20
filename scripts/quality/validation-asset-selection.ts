import { bindingMutations } from "./validation-binding-mutations";
import { consumerMutations } from "./validation-consumer-mutations";
import { resolverMutations } from "./validation-resolver-mutations";

export const strictSelectionScopeMutations = [
  ...resolverMutations,
  ...bindingMutations,
  ...consumerMutations,
] as const;
