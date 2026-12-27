// Use the compiled production recognizer rather than an approximate keyword count.
// Run npm --prefix web test first (or pass --compiled paths via BANK_GRAPH_MODULE).
import { execFileSync } from "node:child_process";
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";
import path from "node:path";

const require = createRequire(import.meta.url);
const root = fileURLToPath(new URL("../../", import.meta.url));
const { schoolGraph } = require(process.env.BANK_GRAPH_MODULE ||
  path.join(root, "web/dist/node-tests/features/math-tutor/lib/high-school-graph.js"));
const input = execFileSync(process.env.PYTHON || "python", ["-c", [
  "import json",
  "from mathtutor.question_bank.highschool import questions, public",
  "print(json.dumps(list(map(public,questions().values()))))",
].join("\n")], { cwd: root, env: { ...process.env, PYTHONPATH: path.join(root, "src") }, encoding: "utf8" });

const byGroup = {};
for (const q of JSON.parse(input)) {
  const group = byGroup[q.source] ??= { total: 0, functions: 0, solids: 0, ids: [] };
  group.total++;
  const scene = schoolGraph(q.text);
  if (!scene) continue;
  if (scene.kind === "function") group.functions++;
  if (scene.kind === "solid") group.solids++;
  group.ids.push(q.id);
}
console.log(JSON.stringify(byGroup, null, 2));
