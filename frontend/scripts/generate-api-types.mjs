import { spawnSync } from "node:child_process";
import { rmSync } from "node:fs";
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";

const frontend = resolve(fileURLToPath(new URL("..", import.meta.url)));
const python = process.env.PYTHON ?? (process.platform === "win32" ? "py" : "python3");

function run(command, args) {
  const result = spawnSync(command, args, { cwd: frontend, stdio: "inherit" });
  if (result.error) throw result.error;
  if (result.status !== 0) process.exit(result.status ?? 1);
}

try {
  run(python, ["scripts/export-openapi.py"]);
  run(process.execPath, [
    "node_modules/openapi-typescript/bin/cli.js",
    "openapi.generated.json",
    "--output",
    "src/lib/generated-api.ts",
  ]);
} finally {
  rmSync(resolve(frontend, "openapi.generated.json"), { force: true });
}
