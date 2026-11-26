import { execSync } from "node:child_process";
import { existsSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { networkInterfaces } from "node:os";
import { fileURLToPath } from "node:url";

const __dirname = dirname(fileURLToPath(import.meta.url));
const root = resolve(__dirname, "..");
const packageJson = JSON.parse(readFileSync(join(root, "package.json"), "utf8"));
const packageVersion = String(packageJson.version || "0.0.0");
const appData = process.env.APPDATA;
if (!appData) throw new Error("APPDATA is required");

const hostConfigPath = join(appData, "inkscript-studio", "server-connection.json");
if (!existsSync(hostConfigPath)) {
  throw new Error("Host connection config not found. Start the host app once before packaging the client.");
}

const hostConfig = JSON.parse(readFileSync(hostConfigPath, "utf8"));
const port = Number(hostConfig.port || 43110);
const lanAddresses = () => {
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
};
const hostAddresses = lanAddresses();
const remoteUrl = String(
  process.env.INKSCRIPT_CLIENT_SERVER || `http://${hostAddresses[0]}:${port}`
).replace(/\/+$/, "");
const remoteUrls = process.env.INKSCRIPT_CLIENT_SERVER
  ? [remoteUrl]
  : hostAddresses.map((address) => `http://${address}:${port}`);
const clientConfigPath = join(root, "resources", "client-connection.json");
const clientConfig = {
  mode: "client",
  lockedMode: true,
  host: "0.0.0.0",
  port,
  ports: [port, 43112, 43113, 43114, 43115].filter((value, index, values) => values.indexOf(value) === index),
  remoteUrl,
  remoteUrls,
  hostName: process.env.COMPUTERNAME || "",
  discoveryPort: 43111,
  token: String(hostConfig.token || ""),
  tokenVersion: 2
};

if (!clientConfig.token) throw new Error("Host access token is empty");

writeFileSync(clientConfigPath, JSON.stringify(clientConfig, null, 2), "utf8");
try {
  execSync("npm run build", { cwd: root, stdio: "inherit" });
  execSync(
    "npx electron-builder --win --x64 --config.artifactName=InkScript 墨剧工坊-客户端-Setup-${version}.${ext}",
    { cwd: root, stdio: "inherit" }
  );
  console.log(JSON.stringify({
    mode: "client",
    remoteUrl,
    tokenPresent: true,
    artifact: `release/InkScript 墨剧工坊-客户端-Setup-${packageVersion}.exe`
  }, null, 2));
} finally {
  rmSync(clientConfigPath, { force: true });
}
