import { createHash } from "node:crypto";
import { execFileSync } from "node:child_process";
import { existsSync, readFileSync, readdirSync, statSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = dirname(fileURLToPath(import.meta.url));
const root = resolve(__dirname, "..");
const requireSignature = process.argv.includes("--require-signature");
const packageJson = JSON.parse(readFileSync(join(root, "package.json"), "utf8"));
const releaseDir = join(root, "release");
const artifacts = existsSync(releaseDir)
  ? readdirSync(releaseDir)
    .filter((name) => name.endsWith(`-Setup-${packageJson.version}.exe`))
    .map((name) => join(releaseDir, name))
  : [];

if (artifacts.length < 2) {
  console.error(`MISSING release installers for version ${packageJson.version}`);
  process.exit(1);
}

function signatureStatus(filePath) {
  if (process.platform !== "win32") return "Unavailable";
  const quoted = filePath.replace(/'/g, "''");
  try {
    return execFileSync(
      "powershell.exe",
      [
        "-NoProfile",
        "-Command",
        `Import-Module Microsoft.PowerShell.Security -ErrorAction Stop; (Get-AuthenticodeSignature -LiteralPath '${quoted}').Status`
      ],
      { encoding: "utf8", stdio: ["ignore", "pipe", "ignore"] }
    ).trim();
  } catch {
    return "Unavailable";
  }
}

let failed = false;
for (const filePath of artifacts) {
  const file = statSync(filePath);
  const hash = createHash("sha256").update(readFileSync(filePath)).digest("hex");
  const signature = signatureStatus(filePath);
  console.log(`FILE      ${filePath}`);
  console.log(`VERSION   ${packageJson.version}`);
  console.log(`SIZE      ${(file.size / 1024 / 1024).toFixed(2)} MB`);
  console.log(`SHA256    ${hash}`);
  console.log(`SIGNATURE ${signature}`);
  console.log("");
  if (requireSignature && signature !== "Valid") failed = true;
}

if (failed) process.exit(1);
console.log("RELEASE_CHECK_OK");
