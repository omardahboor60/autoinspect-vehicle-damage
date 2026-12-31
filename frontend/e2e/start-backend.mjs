// Starts an isolated AutoInspect AI API for the end-to-end tests.
//
// Everything lives in <OS temp>/autoinspect-e2e (outside OneDrive): database, uploads, backups
// and signing key. The directory is wiped at the start of every run, so the tests never touch the real
// database or photos and never reuse old state. (Playwright kills the server process tree on
// exit, which on Windows skips exit handlers, hence cleaning at start rather than at the end.)
import { spawn, spawnSync } from "node:child_process";
import { randomBytes } from "node:crypto";
import { existsSync, mkdirSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const backendDir = path.resolve(here, "..", "..", "backend");
const port = process.env.E2E_API_PORT ?? "8100";
const frontendOrigin = process.env.E2E_WEB_ORIGIN ?? "http://localhost:3100";

const python = [
  path.join(backendDir, ".venv", "Scripts", "python.exe"),
  path.join(backendDir, ".venv", "bin", "python"),
].find((p) => existsSync(p));
if (!python) {
  console.error(`No backend virtual environment found in ${backendDir}/.venv`);
  process.exit(1);
}

const workDir = path.join(tmpdir(), "autoinspect-e2e");
rmSync(workDir, { recursive: true, force: true });
mkdirSync(workDir, { recursive: true });
const env = {
  ...process.env,
  AUTOINSPECT_ENVIRONMENT: "test",
  AUTOINSPECT_DATABASE_URL: `sqlite:///${path.join(workDir, "e2e.db").replaceAll("\\", "/")}`,
  AUTOINSPECT_STORAGE_DIR: path.join(workDir, "uploads"),
  AUTOINSPECT_MODELS_DIR: path.join(workDir, "models"),
  AUTOINSPECT_BACKUP_DIR: path.join(workDir, "backups"),
  AUTOINSPECT_SECRET_KEY_FILE: path.join(workDir, ".secret_key"),
  AUTOINSPECT_SECRET_KEY: randomBytes(32).toString("hex"),
  AUTOINSPECT_CORS_ORIGINS: frontendOrigin,
  AUTOINSPECT_REGISTER_MAX_PER_IP: "200",
  AUTOINSPECT_LOGIN_MAX_FAILURES_PER_IP: "200",
  AUTOINSPECT_LOG_LEVEL: "WARNING",
};

const migrate = spawnSync(python, ["-m", "app.cli", "db", "upgrade"], {
  cwd: backendDir,
  env,
  stdio: "inherit",
});
if (migrate.status !== 0) {
  process.exit(migrate.status ?? 1);
}

const server = spawn(
  python,
  ["-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", port],
  { cwd: backendDir, env, stdio: "inherit" },
);

const stop = () => {
  server.kill();
};
process.on("SIGINT", stop);
process.on("SIGTERM", stop);
server.on("exit", (code) => {
  process.exit(code ?? 0);
});
