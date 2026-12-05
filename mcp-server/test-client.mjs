import path from "node:path";
import { fileURLToPath } from "node:url";
import { Client } from "@modelcontextprotocol/sdk/client/index.js";
import { StdioClientTransport } from "@modelcontextprotocol/sdk/client/stdio.js";

const here = path.dirname(fileURLToPath(import.meta.url));
const repoRoot = path.resolve(here, "..");
const transport = new StdioClientTransport({
  command: "node",
  args: [path.join(here, "dist", "index.js")],
  cwd: repoRoot,
  env: { ...process.env },
  stderr: "inherit",
});
const client = new Client({ name: "redmule-test", version: "1.0.0" });
await client.connect(transport);

let failed = false;
const tools = await client.listTools();
console.log("listTools:", tools.tools.map((t) => t.name).join(", "));

const calls = [
  ["run_exam", { demo_seed: 42 }],
  ["get_insights", {}],
  ["generate_training_data", { n_scenarios: 10 }],
];
for (const [name, args] of calls) {
  const t0 = Date.now();
  const res = await client.callTool({ name, arguments: args }, undefined, { timeout: 600_000 });
  const text = res.content?.[0]?.text ?? "";
  console.log(`\n=== ${name} (${((Date.now() - t0) / 1000).toFixed(1)}s) isError=${!!res.isError}`);
  console.log(text.length > 3000 ? text.slice(0, 3000) + "\n...[truncated]" : text);
  if (process.env.MCP_DUMP_DIR) {
    const { writeFile } = await import("node:fs/promises");
    await writeFile(path.join(process.env.MCP_DUMP_DIR, `${name}.json`), text);
  }
  if (res.isError) failed = true;
  else {
    try { JSON.parse(text); } catch { console.log("!! not valid JSON"); failed = true; }
  }
}
await client.close();
console.log(failed ? "\nFAIL" : "\nPASS");
process.exit(failed ? 1 : 0);
