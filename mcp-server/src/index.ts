import { execFile } from "node:child_process";
import { readFile } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { McpServer } from "@modelcontextprotocol/sdk/server/mcp.js";
import { StdioServerTransport } from "@modelcontextprotocol/sdk/server/stdio.js";
import { z } from "zod";

const REPO_ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../..");
const PYTHON = process.env.REDMULE_PYTHON || "python3";
const RESULTS_PATH = path.join(REPO_ROOT, "results.json");
const TIMEOUT_MS = 300_000;
const MAX_BUFFER = 10 * 1024 * 1024;

type Json = Record<string, unknown>;

function runRinger(args: string[]): Promise<string> {
  return new Promise((resolve, reject) => {
    execFile(
      PYTHON,
      ["ringer.py", ...args],
      { cwd: REPO_ROOT, timeout: TIMEOUT_MS, maxBuffer: MAX_BUFFER },
      (error, stdout, stderr) => {
        if (error) {
          const detail = String(stderr || stdout || "").trim().split("\n").slice(-20).join("\n");
          reject(new Error(`ringer.py ${args.join(" ")} failed: ${error.message}${detail ? `\n${detail}` : ""}`));
          return;
        }
        resolve(String(stdout));
      },
    );
  });
}

function ok(obj: unknown) {
  return { content: [{ type: "text" as const, text: JSON.stringify(obj, null, 2) }] };
}

function fail(err: unknown) {
  const message = err instanceof Error ? err.message : String(err);
  return { isError: true, content: [{ type: "text" as const, text: message }] };
}

async function readResults(): Promise<Json> {
  let raw: string;
  try {
    raw = await readFile(RESULTS_PATH, "utf8");
  } catch {
    throw new Error("results.json not found: run run_exam first");
  }
  return JSON.parse(raw) as Json;
}

function pick(src: Json, keys: string[]): Json {
  const out: Json = {};
  for (const k of keys) if (src[k] !== undefined) out[k] = src[k];
  return out;
}

const SUMMARY_KEYS = [
  "name",
  "practice",
  "exam",
  "exam_min",
  "exam_max",
  "exam_runs",
  "overfit_gap",
  "escape_rate",
  "false_alarm_rate",
  "hints",
  "coverage",
];
const INSIGHT_KEYS = ["hints", "coverage", "top_features"];

function mapModels(results: Json, keys: string[]): Json {
  const models = (results.models ?? {}) as Record<string, Json>;
  const out: Json = {};
  for (const id of ["A", "B"]) if (models[id]) out[id] = pick(models[id], keys);
  return out;
}

const server = new McpServer({ name: "redmule", version: "1.0.0" });

server.registerTool(
  "generate_training_data",
  {
    description:
      "Generate a synthetic fraud-ring training dataset (CSV under data/) via ringer.py. Use when you need fresh labelled training data before training or comparing detectors.",
    inputSchema: {
      n_scenarios: z.number().int().min(2).max(2000).default(120).describe("Number of scenarios to simulate"),
      private_mode: z.boolean().default(true).describe("Hide amounts (private mode); false = public"),
      randomised: z.boolean().default(true).describe("Randomise fraud patterns; false = fixed patterns"),
    },
  },
  async ({ n_scenarios, private_mode, randomised }) => {
    try {
      const args = ["--generate", "--n-scenarios", String(n_scenarios)];
      if (private_mode === false) args.push("--public");
      if (randomised === false) args.push("--unrandomised");
      const stdout = await runRinger(args);
      const lines = stdout.split("\n").map((l) => l.trim()).filter((l) => l.length > 0);
      const last = lines[lines.length - 1];
      if (!last) throw new Error("ringer.py produced no output");
      return ok(JSON.parse(last));
    } catch (err) {
      return fail(err);
    }
  },
);

server.registerTool(
  "run_exam",
  {
    description:
      "Train and evaluate detector models A and B on the fraud-ring exam (takes 1-3 minutes) and return a compact score summary. Use to measure detector performance after changing data or settings. By default each run uses fresh secret exam seeds; set demo_seed only for reproducible demos.",
    inputSchema: {
      private_mode: z.boolean().default(true).describe("Hide amounts (private mode); false = public"),
      demo_seed: z
        .number()
        .int()
        .optional()
        .describe("Fixed exam seed for reproducible demos; omit to use fresh secret exam seeds"),
    },
  },
  async ({ private_mode, demo_seed }) => {
    try {
      const args = private_mode === false ? ["--public"] : [];
      if (demo_seed !== undefined) args.push("--demo-seed", String(demo_seed));
      await runRinger(args);
      const results = await readResults();
      const summary: Json = { private_mode: results.private_mode ?? private_mode };
      if (results.demo_seed !== undefined) summary.demo_seed = results.demo_seed;
      if (results.n_exams !== undefined) summary.n_exams = results.n_exams;
      summary.models = mapModels(results, SUMMARY_KEYS);
      return ok(summary);
    } catch (err) {
      return fail(err);
    }
  },
);

server.registerTool(
  "get_insights",
  {
    description:
      "Return the hints, coverage and top features for models A and B from the latest exam results. Use to understand why detectors miss fraud without rerunning the exam.",
    inputSchema: {},
  },
  async () => {
    try {
      const results = await readResults();
      return ok({ models: mapModels(results, INSIGHT_KEYS) });
    } catch (err) {
      return fail(err);
    }
  },
);

await server.connect(new StdioServerTransport());
