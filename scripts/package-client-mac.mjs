import { execFileSync } from "node:child_process";
import {
  cpSync,
  existsSync,
  mkdirSync,
  readFileSync,
  rmSync,
  writeFileSync
} from "node:fs";
import { networkInterfaces, hostname } from "node:os";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = dirname(fileURLToPath(import.meta.url));
const root = resolve(__dirname, "..");
const packageJson = JSON.parse(readFileSync(join(root, "package.json"), "utf8"));
const electronPackage = JSON.parse(
  readFileSync(join(root, "node_modules", "electron", "package.json"), "utf8")
);
const version = String(packageJson.version || "0.0.0");
const electronVersion = String(electronPackage.version || "44.4.3");
const electronMirror = String(
  process.env.ELECTRON_MIRROR || "https://npmmirror.com/mirrors/electron"
).replace(/\/+$/, "");

function findHostConfig() {
  const candidates = [
    process.env.INKSCRIPT_HOST_CONFIG,
    process.env.APPDATA
      ? join(process.env.APPDATA, "inkscript-studio", "server-connection.json")
      : "",
    process.env.HOME
      ? join(process.env.HOME, "Library", "Application Support", "inkscript-studio", "server-connection.json")
      : ""
  ].filter(Boolean);
  return candidates.find((candidate) => existsSync(candidate)) || null;
}

function lanAddresses() {
  const results = [];
  for (const entries of Object.values(networkInterfaces())) {
    for (const entry of entries || []) {
      if ((entry.family === "IPv4" || entry.family === 4) && !entry.internal) {
        if (
          entry.address.startsWith("192.168.56.") ||
          entry.address.startsWith("172.19.")
        ) {
          continue;
        }
        if (!results.includes(entry.address)) results.push(entry.address);
      }
    }
  }
  return results.length ? results : ["127.0.0.1"];
}

function pythonCommand() {
  return process.env.PYTHON || (process.platform === "win32" ? "python" : "python3");
}

async function download(url, target) {
  if (existsSync(target)) return;
  mkdirSync(dirname(target), { recursive: true });
  const response = await fetch(url);
  if (!response.ok) throw new Error(`Electron download failed: HTTP ${response.status}`);
  const buffer = Buffer.from(await response.arrayBuffer());
  writeFileSync(target, buffer);
}

function extractZip(source, target) {
  rmSync(target, { recursive: true, force: true });
  execFileSync(pythonCommand(), [
    join(root, "scripts", "mac-zip-utils.py"),
    "extract",
    source,
    target
  ], { stdio: "inherit" });
}

function zipApp(source, target) {
  rmSync(target, { force: true });
  execFileSync(pythonCommand(), [
    join(root, "scripts", "mac-zip-utils.py"),
    "zip",
    source,
    target
  ], { stdio: "inherit" });
}

function replacePlistValue(plist, key, value) {
  const pattern = new RegExp(
    `(<key>${key}</key>\\s*<string>)(.*?)(</string>)`,
    "s"
  );
  return pattern.test(plist)
    ? plist.replace(pattern, `$1${value}$3`)
    : plist;
}

function updateInfoPlist(app) {
  const plistPath = join(app, "Contents", "Info.plist");
  let plist = readFileSync(plistPath, "utf8");
  plist = replacePlistValue(plist, "CFBundleDisplayName", "InkScript 墨剧工坊");
  plist = replacePlistValue(plist, "CFBundleName", "InkScript 墨剧工坊");
  plist = replacePlistValue(plist, "CFBundleIdentifier", "com.inkscript.studio");
  plist = replacePlistValue(plist, "CFBundleShortVersionString", version);
  plist = replacePlistValue(plist, "CFBundleVersion", version);
  writeFileSync(plistPath, plist, "utf8");
}

function writeMinimalPackageJson(app) {
  writeFileSync(
    join(app, "package.json"),
    JSON.stringify({
      name: "inkscript-studio",
      version,
      private: true,
      type: "module",
      main: "electron/main.mjs"
    }, null, 2),
    "utf8"
  );
}

function prepareApp(stagingRoot, arch, clientConfig) {
  const app = join(stagingRoot, "InkScript 墨剧工坊.app");
  const electronApp = join(stagingRoot, "Electron.app");
  cpSync(electronApp, app, {
    recursive: true,
    force: true,
    errorOnExist: false
  });

  const resources = join(app, "Contents", "Resources");
  const appDir = join(resources, "app");
  mkdirSync(appDir, { recursive: true });
  for (const directory of ["electron", "server", "presets", "skills"]) {
    cpSync(join(root, directory), join(appDir, directory), {
      recursive: true,
      force: true
    });
  }
  cpSync(join(root, "renderer", "dist"), join(appDir, "renderer", "dist"), {
    recursive: true,
    force: true
  });
  mkdirSync(join(appDir, "resources"), { recursive: true });
  cpSync(join(root, "resources", "icon.png"), join(appDir, "resources", "icon.png"), {
    force: true
  });
  cpSync(join(root, "resources", "icon.icns"), join(resources, "electron.icns"), {
    force: true
  });
  writeMinimalPackageJson(appDir);

  const bundledResources = join(resources, "resources");
  mkdirSync(bundledResources, { recursive: true });
  writeFileSync(
    join(bundledResources, "client-connection.json"),
    JSON.stringify(clientConfig, null, 2),
    "utf8"
  );
  updateInfoPlist(app);
  return app;
}

const hostConfigPath = findHostConfig();
if (!hostConfigPath) {
  throw new Error("Host connection config not found. Start the Windows host once before packaging the Mac client.");
}
const hostConfig = JSON.parse(readFileSync(hostConfigPath, "utf8"));
const port = Number(hostConfig.port || 43110);
const hostAddresses = lanAddresses();
const remoteUrl = String(
  process.env.INKSCRIPT_CLIENT_SERVER || `http://${hostAddresses[0]}:${port}`
).replace(/\/+$/, "");
const remoteUrls = process.env.INKSCRIPT_CLIENT_SERVER
  ? [remoteUrl]
  : hostAddresses.map((address) => `http://${address}:${port}`);
const clientConfig = {
  mode: "client",
  lockedMode: true,
  host: "0.0.0.0",
  port,
  ports: [port, 43112, 43113, 43114, 43115].filter((value, index, values) => values.indexOf(value) === index),
  remoteUrl,
  remoteUrls,
  hostName: process.env.COMPUTERNAME || hostname(),
  discoveryPort: 43111,
  token: String(hostConfig.token || ""),
  tokenVersion: 2
};
if (!clientConfig.token) throw new Error("Host access token is empty");

mkdirSync(join(root, "release"), { recursive: true });
mkdirSync(join(root, "artifacts", "mac-cache"), { recursive: true });
for (const arch of ["x64", "arm64"]) {
  const electronZip = join(
    root,
    "artifacts",
    "mac-cache",
    `electron-v${electronVersion}-darwin-${arch}.zip`
  );
  await download(
    `${electronMirror}/${electronVersion}/electron-v${electronVersion}-darwin-${arch}.zip`,
    electronZip
  );
  const extractDir = join(root, "artifacts", "mac-build", arch);
  extractZip(electronZip, extractDir);
  const app = prepareApp(extractDir, arch, clientConfig);
  const output = join(root, "release", `InkScript 墨剧工坊-客户端-mac-${arch}-v${version}.zip`);
  zipApp(app, output);
  console.log(JSON.stringify({ arch, output, remoteUrl, tokenPresent: true }, null, 2));
}
