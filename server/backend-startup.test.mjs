import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";

const root = dirname(dirname(fileURLToPath(import.meta.url)));

test("backend startup tolerates slow database and Skill synchronization", () => {
  const source = readFileSync(join(root, "electron", "main.mjs"), "utf8");
  assert.match(source, /BACKEND_STARTUP_TIMEOUT_MS\s*=\s*60000/);
  assert.match(source, /probeServerUrl\(candidateUrl,\s*activeToken,\s*1500\)/);
  assert.match(source, /async function waitForBackendReady\(\)/);
  assert.match(source, /backendReadyPromise\s*=\s*startBackend\(\)\.catch/);
  assert.doesNotMatch(source, /}, 15000\);/);
});

test("client UI retries failed host connections and host watchdog runs every minute", () => {
  const renderer = readFileSync(join(root, "renderer", "src", "App.jsx"), "utf8");
  const watchdogInstaller = readFileSync(join(root, "scripts", "install-host-watchdog.ps1"), "utf8");
  assert.match(renderer, /window\.setInterval\(retry,\s*5000\)/);
  assert.match(renderer, /正在自动重连/);
  assert.match(watchdogInstaller, /InkScript-Watchdog-1min/);
  assert.match(watchdogInstaller, /-RepetitionInterval \(New-TimeSpan -Minutes 1\)/);
});
