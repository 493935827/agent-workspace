/**
 * Compatibility entry for the frozen baseline chat route, which consumes
 * `import { graph } from "@/agent"` (contract.md §agent 接线: export name and
 * shape must not change). The agent implementation lives at src/lib/agent.ts
 * (contract §文件归属, impl-tools): 8 serial tools, no weather/search.
 */
export { graph } from "./lib/agent";
