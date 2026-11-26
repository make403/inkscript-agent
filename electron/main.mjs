import { app, BrowserWindow, dialog, ipcMain, Menu, safeStorage, shell } from "electron";
import { execFileSync, spawn } from "node:child_process";
import { randomBytes, randomUUID } from "node:crypto";
import { createSocket } from "node:dgram";
import { cp, mkdir, writeFile } from "node:fs/promises";
import {
  copyFileSync,
  existsSync,
  mkdirSync,
  readFileSync,
  readdirSync,
  renameSync,
  statSync,
  unlinkSync,
  writeFileSync
} from "node:fs";
import { request as httpRequest } from "node:http";
import { request as httpsRequest } from "node:https";
import { createConnection, createServer } from "node:net";
import { networkInterfaces } from "node:os";
import { basename, dirname, extname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import {
  collectDramaNews,
  createLearningLoginWindow,
  discoverPublicDramaItems,
  getLearningLoginStatus,
  listLearningPlatforms
} from "./web-learning.mjs";
import { tryLocalToolAnswer } from "../server/local-tools.mjs";
import { buildWorkflowPrompt } from "../server/creation-workflow.mjs";
import { buildBenchmarkPrompt } from "../server/benchmark-reskin.mjs";
import { executeToolCall, toolDefinitions } from "./tool-runtime.mjs";
import { moveFilesToRoot, writeOutputFile } from "./output-files.mjs";
import { inlineKnowledgeFiles } from "./inline-files.mjs";
import { extractPathMentions } from "./path-mentions.mjs";
import { createBenchmarkDeliveryPackage } from "./benchmark-delivery.mjs";
import { isBenchmarkWriteCall, shouldForceBenchmarkWrite } from "./execution-policy.mjs";

const __dirname = dirname(fileURLToPath(import.meta.url));

/*
 * Electron 主进程同时承担三种职责：桌面窗口、主机连接管理、模型与工具调用。
 * 主机模式下，它会拉起本地 Fastify 服务；客户端模式下只连接远端主机。
 * 两种模式共用同一套模型请求和工具运行代码，修改连接流程时要同时验证 host/client。
 */
const isDev = Boolean(process.env.VITE_DEV_SERVER_URL);
const APP_VERSION = app.getVersion();
const APP_NAME = app.getName();
const IS_TEST_BUILD = /test/i.test(APP_VERSION)
  || /-test/i.test(APP_NAME)
  || /测试/.test(APP_NAME);
const windowIconPath = join(__dirname, "..", "resources", "icon.png");
const UI_ZOOM_FACTOR = 1.18;
const ACCESS_TOKEN_BYTES = 32;
const ACCESS_BASE_PORT = IS_TEST_BUILD ? 43210 : 43110;
const DISCOVERY_PORT = IS_TEST_BUILD ? 43121 : 43111;
const BACKEND_STARTUP_TIMEOUT_MS = 60000;
const DEFAULT_ACCESS_PORTS = IS_TEST_BUILD
  ? [43210, 43212, 43213, 43214, 43215]
  : [43110, 43112, 43113, 43114, 43115];
const USER_DATA_FOLDER = IS_TEST_BUILD ? "inkscript-studio-test" : "inkscript-studio";
const hasExplicitUserDataDir = process.argv.some((argument) => argument.startsWith("--user-data-dir="));
if (process.env.INKSCRIPT_USER_DATA_DIR) {
  app.setPath("userData", process.env.INKSCRIPT_USER_DATA_DIR);
} else if (!hasExplicitUserDataDir) {
  app.setPath("userData", join(app.getPath("appData"), USER_DATA_FOLDER));
}

app.setAppUserModelId(IS_TEST_BUILD ? "com.inkscript.studio.test" : "com.inkscript.studio");
const hasSingleInstanceLock = app.requestSingleInstanceLock();
if (!hasSingleInstanceLock) {
  app.whenReady().then(() => app.exit(0));
} else {
  app.on("second-instance", () => {
    if (!mainWindow) return;
    if (mainWindow.isMinimized()) mainWindow.restore();
    mainWindow.show();
    mainWindow.focus();
  });
}

let mainWindow = null;
let backendProcess = null;
let backendUrl = null;
let backendReadyPromise = null;
let publicDiscoveryRunning = null;
let activeToken = "";
let connectionConfig = null;
let lastConnectionError = null;
let discoveryResponder = null;
let backendHealthCheckedAt = 0;
let backendHealthPromise = null;
let backendAccessPorts = [];
const relayServers = [];
let connectionHeartbeat = null;
let lastReportedConnectionError = null;
const conversationOutputRoots = new Map();

function createAccessToken() {
  return randomBytes(ACCESS_TOKEN_BYTES).toString("hex");
}

function normalizeAccessToken(value) {
  return String(value || "").trim();
}

function connectionConfigPath() {
  return join(app.getPath("userData"), "server-connection.json");
}

function defaultConnectionConfig() {
  return {
    mode: "host",
    host: "0.0.0.0",
    port: ACCESS_BASE_PORT,
    ports: [...DEFAULT_ACCESS_PORTS],
    remoteUrl: "",
    remoteUrls: [],
    clientId: "host",
    token: createAccessToken(),
    tokenVersion: 2
  };
}

function createClientId() {
  return `CLI-${randomBytes(12).toString("hex").toUpperCase()}`;
}

function bundledConnectionConfigPath() {
  const candidates = [
    join(process.resourcesPath || "", "resources", "client-connection.json"),
    join(__dirname, "..", "resources", "client-connection.json")
  ];
  return candidates.find((candidate) => candidate && existsSync(candidate)) || null;
}

function readBundledConnectionConfig() {
  const path = bundledConnectionConfigPath();
  if (!path) return null;
  try {
    return JSON.parse(readFileSync(path, "utf8"));
  } catch {
    return null;
  }
}

function loadConnectionConfig() {
  const path = connectionConfigPath();
  const bundled = readBundledConnectionConfig();
  if (existsSync(path)) {
    try {
      const parsed = JSON.parse(readFileSync(path, "utf8"));
      if (bundled?.lockedMode) {
        const forcedClientConfig = {
          ...defaultConnectionConfig(),
          ...parsed,
          mode: "client",
          lockedMode: true,
          host: "0.0.0.0",
          port: Number(bundled.port || parsed.port || ACCESS_BASE_PORT),
          remoteUrl: normalizeBaseUrl(bundled.remoteUrl || parsed.remoteUrl),
          hostName: bundled.hostName || parsed.hostName || "",
          discoveryPort: Number(bundled.discoveryPort || parsed.discoveryPort || DISCOVERY_PORT),
          clientId: parsed.clientId && parsed.clientId !== "host" ? parsed.clientId : createClientId(),
          token: Number(bundled.tokenVersion || 0) >= 2
            ? normalizeAccessToken(bundled.token)
            : createAccessToken(),
          tokenVersion: 2
        };
        writeFileSync(path, JSON.stringify(forcedClientConfig, null, 2), "utf8");
        return forcedClientConfig;
      }
      const mode = parsed.mode === "client" ? "client" : "host";
      const clientId = parsed.clientId || (mode === "client" ? createClientId() : "host");
      const tokenVersion = Number(parsed.tokenVersion || 0);
      const config = {
        ...defaultConnectionConfig(),
        ...parsed,
        mode,
        clientId,
        port: Number(parsed.port || ACCESS_BASE_PORT),
        token: tokenVersion >= 2 ? normalizeAccessToken(parsed.token) : createAccessToken(),
        tokenVersion: 2
      };
      if (
        config.clientId !== parsed.clientId
        || config.token !== parsed.token
        || config.tokenVersion !== parsed.tokenVersion
      ) {
        writeFileSync(path, JSON.stringify(config, null, 2), "utf8");
      }
      return config;
    } catch {
      // Fall through to a fresh config.
    }
  }
  const base = defaultConnectionConfig();
  const created = bundled
    ? {
        ...base,
        ...bundled,
        mode: "client",
        host: "0.0.0.0",
        port: Number(bundled.port || base.port),
        clientId: createClientId(),
        token: Number(bundled.tokenVersion || 0) >= 2
          ? normalizeAccessToken(bundled.token)
          : base.token,
        tokenVersion: 2
      }
    : base;
  writeFileSync(path, JSON.stringify(created, null, 2), "utf8");
  return created;
}

function saveConnectionConfig(next) {
  writeFileSync(connectionConfigPath(), JSON.stringify(next, null, 2), "utf8");
  connectionConfig = next;
}

function normalizeBaseUrl(value) {
  return String(value || "").trim().replace(/\/+$/, "");
}

function connectionPorts(config = connectionConfig) {
  // 顺序不能随便打乱。用户配置的端口优先，后面的端口只用于主机端口冲突时接管。
  const values = [
    Number(config?.port || 0),
    ...(Array.isArray(config?.ports) ? config.ports : []),
    ...DEFAULT_ACCESS_PORTS
  ];
  return [...new Set(values)]
    .map((value) => Number(value))
    .filter((value) => Number.isInteger(value) && value >= 1024 && value <= 65535 && value !== DISCOVERY_PORT);
}

function installationRoot() {
  if (!app.isPackaged) return join(__dirname, "..");
  if (process.platform === "darwin") {
    return resolve(app.getAppPath(), "..", "..", "..");
  }
  return resolve(app.getAppPath(), "..", "..");
}

function systemInfoPaths() {
  const userData = app.getPath("userData");
  return {
    userData,
    data: join(userData, "data"),
    logs: join(userData, "logs"),
    backups: join(userData, "backups"),
    diagnostics: join(userData, "diagnostics"),
    outputs: join(userData, "outputs")
  };
}

function safeConversationFolder(value) {
  // Windows 不允许这些字符，末尾的点和空格也会让资源管理器创建目录失败。
  const name = String(value || "新对话")
    .trim()
    .replace(/[<>:"/\\|?*\u0000-\u001f]/g, "-")
    .replace(/[.\s]+$/g, "")
    .slice(0, 60);
  return name && name !== "." && name !== ".." ? name : "新对话";
}

function defaultOutputRoot(conversation) {
  return join(
    installationRoot(),
    "log",
    safeConversationFolder(conversation?.title || conversation?.id || "新对话")
  );
}

const creationStageLabels = {
  requirements: "需求访谈",
  selection: "选型与防雷同",
  setup: "设定卡",
  story_engine: "故事引擎",
  outline: "分集大纲",
  episodes: "剧本创作",
  review: "审核与自检",
  rewrite: "定向重写",
  complete: "完成"
};

const benchmarkStageLabels = {
  source: "复刻导入",
  analysis: "机制拆解",
  differentiation: "差异锚点",
  reskin_plan: "换皮方案",
  outline: "新大纲",
  episodes: "新剧本",
  review: "骨架校验",
  complete: "完成"
};

const iterationStageLabels = {
  source: "原型导入",
  checkup: "爆款体检卡",
  plan: "迭代方案",
  draft: "卡段迭代稿",
  conservation: "守恒对账",
  review: "过审复核",
  complete: "迭代完成"
};

function stageLabelFor(presetId, stage) {
  const labels = String(presetId || "").startsWith("benchmark")
    ? benchmarkStageLabels
    : presetId === "iteration-mode"
      ? iterationStageLabels
      : creationStageLabels;
  return labels[stage] || "创作过程";
}

function effectiveConversationTitle(conversation, content) {
  const current = String(conversation?.title || "").trim();
  if (current && current !== "新对话") return current;
  return String(content || "").trim().slice(0, 24) || "新对话";
}

function conversationDocumentTitle(conversation, messages, content) {
  const current = String(conversation?.title || "").trim();
  if (current && current !== "新对话") return current;
  const firstUserMessage = Array.isArray(messages)
    ? messages.find((message) => message.role === "user" && String(message.content || "").trim())
    : null;
  return effectiveConversationTitle(conversation, firstUserMessage?.content || content);
}

function stageArtifactName(title, label) {
  return `${safeConversationFolder(title)}_${label}.docx`;
}

function outputRootsPath() {
  return join(app.getPath("userData"), "conversation-output-roots.json");
}

function readOutputRoots() {
  if (!existsSync(outputRootsPath())) return {};
  try {
    return JSON.parse(readFileSync(outputRootsPath(), "utf8"));
  } catch {
    return {};
  }
}

function getConversationOutputRoot(conversation, title) {
  const conversationId = String(conversation?.id || "default");
  const configured = readOutputRoots()[conversationId]
    || conversationOutputRoots.get(conversationId);
  const naturalRoot = defaultOutputRoot({ ...conversation, title });
  const legacyDefaultRoot = join(installationRoot(), "log", "默认");
  if (
    configured
    && resolve(configured).toLowerCase() === resolve(legacyDefaultRoot).toLowerCase()
    && String(title || "").trim()
    && String(title || "").trim() !== "默认"
  ) {
    return naturalRoot;
  }
  return configured || naturalRoot;
}

function setConversationOutputRoot(conversationId, outputRoot) {
  const key = String(conversationId || "default");
  conversationOutputRoots.set(key, outputRoot);
  writeFileSync(outputRootsPath(), JSON.stringify({
    ...readOutputRoots(),
    [key]: outputRoot
  }, null, 2), "utf8");
}

function moveArtifactsToRoot(sourceRoot, targetRoot, documentTitle) {
  const result = { moved: [], failed: [] };
  if (!sourceRoot || !targetRoot || !existsSync(sourceRoot)) return result;
  const sameRoot = process.platform === "win32"
    ? resolve(sourceRoot).toLowerCase() === resolve(targetRoot).toLowerCase()
    : resolve(sourceRoot) === resolve(targetRoot);
  if (sameRoot) return result;
  mkdirSync(targetRoot, { recursive: true });
  const artifactPrefix = documentTitle ? `${safeConversationFolder(documentTitle)}_` : "";
  for (const name of readdirSync(sourceRoot)) {
    if (!name.toLowerCase().endsWith(".docx")) continue;
    if (artifactPrefix && !name.startsWith(artifactPrefix)) continue;
    const source = join(sourceRoot, name);
    const target = join(targetRoot, name);
    if (!statSync(source).isFile()) continue;
    try {
      if (existsSync(target)) {
        copyFileSync(source, target);
        unlinkSync(source);
      } else {
        renameSync(source, target);
      }
      result.moved.push(name);
    } catch (error) {
      result.failed.push({
        fileName: name,
        message: error instanceof Error ? error.message : String(error)
      });
    }
  }
  return result;
}

function extractArtifactPaths(messages) {
  const paths = [];
  for (const message of Array.isArray(messages) ? messages : []) {
    if (message.role !== "assistant") continue;
    let metadata = {};
    try {
      metadata = JSON.parse(message.metadata_json || "{}");
    } catch {
      metadata = {};
    }
    for (const value of [metadata.stageArtifact?.path, metadata.finalArtifact?.path]) {
      if (value) paths.push(String(value));
    }
  }
  return [...new Set(paths)];
}

function isOutputPathResponse(content) {
  const text = String(content || "").trim();
  if (!text || text.length > 300) return false;
  if (/^(默认|未指定|按默认路径|使用默认路径)$/i.test(text)) return true;
  const paths = extractPathMentions(text);
  return paths.length > 0 && /保存|路径|目录|文件夹|放到|导出|默认|^[A-Za-z]:[\\/]/i.test(text);
}

function resolveRequestedOutputRoot(content, conversation, title) {
  const text = String(content || "").trim();
  const defaultRoot = defaultOutputRoot({ ...conversation, title });
  if (/^(默认|未指定|按默认路径|使用默认路径)$/i.test(text)) return defaultRoot;
  const candidate = extractPathMentions(text)[0];
  if (!candidate) return defaultRoot;
  const resolved = resolve(candidate);
  const directory = extname(resolved).toLowerCase() === ".docx"
    ? dirname(resolved)
    : resolved;
  mkdirSync(directory, { recursive: true });
  return directory;
}

async function writeFinalDocumentIfComplete(response, modelReply) {
  // 最终文档由各阶段文档按 preset 顺序重新拼接，不能依赖消息在数据库里的偶然顺序。
  const metadata = modelReply?.assistantMetadata || {};
  const artifact = metadata.stageArtifact;
  if (!artifact?.path || !response || typeof response !== "object") return null;
  let workflow = {};
  try {
    workflow = JSON.parse(response.workflow_json || "{}");
  } catch {
    workflow = {};
  }
  if (workflow.stage !== "complete") return null;

  const title = metadata.documentTitle || response.title || "完整剧本";
  const stageOrder = Object.keys(
    String(response.preset_id || "").startsWith("benchmark")
      ? benchmarkStageLabels
      : response.preset_id === "iteration-mode"
        ? iterationStageLabels
      : creationStageLabels
  );
  const byStage = new Map();
  for (const message of response.messages || []) {
    if (message.role !== "assistant" || !message.content) continue;
    let messageMeta = {};
    try {
      messageMeta = JSON.parse(message.metadata_json || "{}");
    } catch {
      messageMeta = {};
    }
    if (messageMeta.stage) byStage.set(messageMeta.stage, message);
  }
  const orderedMessages = stageOrder
    .map((stage) => byStage.get(stage))
    .filter(Boolean);
  const fallback = (response.messages || []).filter((message) => message.role === "assistant" && message.content).at(-1);
  const content = [
    `# ${title}`,
    "",
    ...(orderedMessages.length ? orderedMessages : fallback ? [fallback] : []).flatMap((message) => {
      let messageMeta = {};
      try {
        messageMeta = JSON.parse(message.metadata_json || "{}");
      } catch {
        messageMeta = {};
      }
      const label = messageMeta.stageLabel || stageLabelFor(response.preset_id, messageMeta.stage);
      return [`## ${label}`, "", message.content, ""];
    })
  ].join("\n");
  const finalFileName = stageArtifactName(title, "最终文档");
  let saved;
  try {
    saved = await writeOutputFile(dirname(artifact.path), finalFileName, content);
  } catch {
    saved = await writeOutputFile(
      join(app.getPath("userData"), "outputs", safeConversationFolder(title)),
      finalFileName,
      content
    );
  }
  const finalArtifact = {
    title,
    fileName: stageArtifactName(title, "最终文档"),
    path: saved.absolutePath,
    relativePath: saved.path,
    stage: "complete"
  };
  const lastAssistant = [...(response.messages || [])].reverse().find((message) => message.role === "assistant");
  if (lastAssistant) {
    let messageMeta = {};
    try {
      messageMeta = JSON.parse(lastAssistant.metadata_json || "{}");
    } catch {
      messageMeta = {};
    }
    lastAssistant.metadata_json = JSON.stringify({ ...messageMeta, finalArtifact });
  }
  return finalArtifact;
}

function lanAddresses() {
  const addresses = [];
  for (const entries of Object.values(networkInterfaces())) {
    for (const entry of entries || []) {
      if ((entry.family === "IPv4" || entry.family === 4) && !entry.internal) {
        addresses.push(entry.address);
      }
    }
  }
  return [...new Set(addresses)];
}

function subnetCandidates(ports = DEFAULT_ACCESS_PORTS) {
  const candidates = new Set();
  const portList = [...new Set((Array.isArray(ports) ? ports : [ports])
    .map((value) => Number(value))
    .filter((value) => Number.isInteger(value) && value > 0 && value <= 65535))];
  const isVirtual = (address) => (
    address.startsWith("192.168.56.") ||
    address.startsWith("10.0.2.") ||
    /^172\.(1[7-9]|2\d|3[01])\./.test(address)
  );
  const addresses = lanAddresses().sort((a, b) => Number(isVirtual(a)) - Number(isVirtual(b)));
  for (const address of addresses) {
    const parts = address.split(".");
    if (parts.length !== 4) continue;
    const prefix = parts.slice(0, 3).join(".");
    for (let host = 1; host <= 254; host += 1) {
      for (const port of portList) {
        candidates.add(`http://${prefix}.${host}:${port}`);
      }
    }
  }
  return [...candidates];
}

async function probeServerUrl(baseUrl, accessToken, timeoutMs = 450) {
  try {
    const response = await fetch(`${baseUrl}/api/health`, {
      headers: { "x-inkscript-token": accessToken },
      signal: AbortSignal.timeout(timeoutMs)
    });
    return response.ok;
  } catch {
    return false;
  }
}

function isPortListening(port) {
  return new Promise((resolve) => {
    const socket = createConnection({ host: "127.0.0.1", port });
    const finish = (value) => {
      socket.removeAllListeners();
      socket.destroy();
      resolve(value);
    };
    socket.setTimeout(1200);
    socket.once("connect", () => finish(true));
    socket.once("timeout", () => finish(false));
    socket.once("error", () => finish(false));
  });
}

function listenerProcessIds(port) {
  if (process.platform !== "win32") return [];
  try {
    const output = execFileSync("netstat", ["-ano", "-p", "tcp"], {
      encoding: "utf8",
      windowsHide: true
    });
    const pids = new Set();
    for (const line of output.split(/\r?\n/)) {
      const columns = line.trim().split(/\s+/);
      if (columns.length < 5 || !/LISTENING/i.test(columns[3])) continue;
      if (!columns[1].endsWith(`:${port}`)) continue;
      const processId = Number(columns[4]);
      if (Number.isInteger(processId) && processId > 0) pids.add(processId);
    }
    return [...pids];
  } catch {
    return [];
  }
}

function processImagePath(processId) {
  if (process.platform !== "win32") return "";
  try {
    return execFileSync("powershell.exe", [
      "-NoProfile",
      "-Command",
      `(Get-Process -Id ${Number(processId)} -ErrorAction SilentlyContinue).Path`
    ], {
      encoding: "utf8",
      windowsHide: true
    }).trim();
  } catch {
    return "";
  }
}

function terminateStaleOwnBackend(port) {
  if (process.platform !== "win32") return false;
  let terminated = false;
  for (const processId of listenerProcessIds(port)) {
    const imagePath = processImagePath(processId);
    if (!imagePath || !/inkscript-studio/i.test(imagePath)) continue;
    try {
      execFileSync("taskkill", ["/PID", String(processId), "/F"], {
        stdio: "ignore",
        windowsHide: true
      });
      terminated = true;
    } catch {}
  }
  return terminated;
}

function startPortRelay(listenPort, targetPort) {
  return new Promise((resolve) => {
    const server = createServer((client) => {
      const upstream = createConnection({ host: "127.0.0.1", port: targetPort });
      const close = () => {
        client.destroy();
        upstream.destroy();
      };
      client.once("error", close);
      upstream.once("error", close);
      client.pipe(upstream);
      upstream.pipe(client);
    });
    server.once("error", () => resolve(null));
    server.listen(listenPort, "0.0.0.0", () => resolve(server));
  });
}

async function startAccessPortRelays() {
  if (connectionConfig?.mode !== "host" || !backendUrl) return;
  const primaryPort = Number(new URL(backendUrl).port);
  if (!Number.isInteger(primaryPort) || primaryPort < 1) return;
  backendAccessPorts = [primaryPort];

  for (const port of connectionPorts(connectionConfig)) {
    if (port === primaryPort || backendAccessPorts.includes(port)) continue;
    if (await isPortListening(port)) continue;
    const server = await startPortRelay(port, primaryPort);
    if (!server) continue;
    relayServers.push(server);
    backendAccessPorts.push(port);
  }
  logStartup(`backend:access-ports ${backendAccessPorts.join(",")}`);
}

function stopAccessPortRelays() {
  for (const server of relayServers.splice(0)) {
    try {
      server.close();
    } catch {}
  }
}

function startConnectionHeartbeat() {
  if (connectionHeartbeat || connectionConfig?.mode !== "client") return;
  const check = async () => {
    try {
      await ensureBackendConnection(true);
      if (lastReportedConnectionError) {
        logStartup(`connection:recovered ${backendUrl}`);
        lastReportedConnectionError = null;
      }
    } catch (error) {
      const message = error instanceof Error ? error.message : String(error);
      lastConnectionError = message;
      if (message !== lastReportedConnectionError) {
        lastReportedConnectionError = message;
        logStartup(`connection:heartbeat-failed ${message}`);
      }
    }
  };
  connectionHeartbeat = setInterval(check, 15000);
  connectionHeartbeat.unref?.();
  check().catch(() => {});
}

function stopConnectionHeartbeat() {
  if (!connectionHeartbeat) return;
  clearInterval(connectionHeartbeat);
  connectionHeartbeat = null;
}

async function discoverRemoteServer(accessToken, preferredUrl) {
  const preferredBases = [
    preferredUrl,
    ...(Array.isArray(connectionConfig?.remoteUrls) ? connectionConfig.remoteUrls : [])
  ]
    .map(normalizeBaseUrl)
    .filter(Boolean);
  const preferredCandidates = preferredBases.flatMap((baseUrl) => {
    try {
      const parsed = new URL(baseUrl);
      return connectionPorts().map((port) => `${parsed.protocol}//${parsed.hostname}:${port}`);
    } catch {
      return [baseUrl];
    }
  });
  for (const preferred of [...new Set(preferredCandidates)]) {
    if (await probeServerUrl(preferred, accessToken, 2500)) return preferred;
  }

  const advertised = await discoverByBroadcast(DISCOVERY_PORT);
  for (const candidate of advertised) {
    if (await probeServerUrl(candidate, accessToken, 2500)) return candidate;
  }

  const candidates = subnetCandidates(connectionPorts());
  for (let index = 0; index < candidates.length; index += 64) {
    const batch = candidates.slice(index, index + 64);
    const matches = await Promise.all(
      batch.map(async (url) => (await probeServerUrl(url, accessToken, 700)) ? url : null)
    );
    const found = matches.find(Boolean);
    if (found) return found;
  }
  throw new Error(`未在局域网中找到InkScript 墨剧工坊主机，请确认主机正在运行并允许端口 ${ACCESS_BASE_PORT}`);
}

async function waitForBackendReady() {
  if (backendReadyPromise) await backendReadyPromise;
  if (backendUrl) return backendUrl;

  // 首次发现失败后不要永久锁死连接状态。发送、心跳和启动加载都可触发一次重连。
  logStartup(`backend:retry mode=${connectionConfig?.mode || "unknown"}`);
  backendReadyPromise = startBackend().catch((error) => {
    lastConnectionError = error instanceof Error ? error.message : String(error);
    logStartup(`backend:retry-failed ${lastConnectionError}`);
    return null;
  });
  await backendReadyPromise;
  if (!backendUrl) throw new Error(lastConnectionError || "Backend is not ready");
  return backendUrl;
}

async function ensureBackendConnection(force = false) {
  await waitForBackendReady();
  if (connectionConfig?.mode !== "client") return backendUrl;
  if (!force && Date.now() - backendHealthCheckedAt < 10000) return backendUrl;
  if (backendHealthPromise) return backendHealthPromise;

  backendHealthPromise = (async () => {
    if (await probeServerUrl(backendUrl, activeToken, 3000)) {
      backendHealthCheckedAt = Date.now();
      lastConnectionError = null;
      return backendUrl;
    }

    const recovered = await discoverRemoteServer(activeToken, backendUrl).catch((error) => {
      lastConnectionError = error instanceof Error ? error.message : String(error);
      return null;
    });
    if (!recovered) {
      throw new Error(lastConnectionError || "主机连接已断开，自动寻找主机失败");
    }
    backendUrl = normalizeBaseUrl(recovered);
    backendHealthCheckedAt = Date.now();
    lastConnectionError = null;
    if (normalizeBaseUrl(connectionConfig?.remoteUrl) !== backendUrl) {
      saveConnectionConfig({ ...connectionConfig, remoteUrl: backendUrl });
    }
    return backendUrl;
  })().finally(() => {
    backendHealthPromise = null;
  });
  return backendHealthPromise;
}

function discoverByBroadcast(port, timeoutMs = 2500) {
  return new Promise((resolve) => {
    const socket = createSocket("udp4");
    const results = new Set();
    let settled = false;
    const finish = () => {
      if (settled) return;
      settled = true;
      try {
        socket.close();
      } catch {}
      resolve([...results]);
    };
    const timer = setTimeout(finish, timeoutMs);
    socket.on("message", (message, remote) => {
      try {
        const payload = JSON.parse(message.toString("utf8"));
        if (payload.type === "INKSCRIPT_HOST") {
          const advertisedPorts = Array.isArray(payload.ports) && payload.ports.length
            ? payload.ports
            : [payload.port];
          for (const advertisedPort of advertisedPorts) {
            const portNumber = Number(advertisedPort);
            if (Number.isInteger(portNumber) && portNumber > 0 && portNumber <= 65535) {
              results.add(`http://${remote.address}:${portNumber}`);
            }
          }
        }
      } catch {
        // Ignore unrelated broadcast traffic.
      }
    });
    socket.on("error", () => {
      clearTimeout(timer);
      finish();
    });
    socket.bind(0, "0.0.0.0", () => {
      socket.setBroadcast(true);
      const message = Buffer.from("INKSCRIPT_DISCOVER");
      const sendDiscovery = () => {
        try {
          socket.send(message, DISCOVERY_PORT, "255.255.255.255");
          for (const address of lanAddresses()) {
            const parts = address.split(".");
            if (parts.length === 4) socket.send(message, DISCOVERY_PORT, `${parts.slice(0, 3).join(".")}.255`);
          }
        } catch {}
      };
      sendDiscovery();
      setTimeout(sendDiscovery, 400);
      setTimeout(sendDiscovery, 900);
    });
  });
}

function startDiscoveryResponder() {
  if (discoveryResponder || connectionConfig?.mode === "client") return;
  const socket = createSocket({ type: "udp4", reuseAddr: true });
  discoveryResponder = socket;
  socket.on("error", () => {
    try {
      socket.close();
    } catch {}
    if (discoveryResponder === socket) discoveryResponder = null;
  });
  socket.on("message", (message, remote) => {
    if (message.toString("utf8") !== "INKSCRIPT_DISCOVER") return;
    const ports = backendAccessPorts.length
      ? backendAccessPorts
      : connectionPorts();
    const payload = Buffer.from(JSON.stringify({
      type: "INKSCRIPT_HOST",
      port: Number(connectionConfig?.port || ACCESS_BASE_PORT),
      ports
    }));
    socket.send(payload, remote.port, remote.address);
  });
  socket.bind(DISCOVERY_PORT, "0.0.0.0");
}

function connectionInfo() {
  const config = connectionConfig || defaultConnectionConfig();
  const port = Number(config.port || ACCESS_BASE_PORT);
  const ports = config.mode === "host" && backendAccessPorts.length
    ? backendAccessPorts
    : connectionPorts(config);
  return {
    mode: config.mode,
    lockedMode: Boolean(config.lockedMode),
    isClientBuild: Boolean(readBundledConnectionConfig()?.lockedMode),
    host: config.host,
    port,
    remoteUrl: config.remoteUrl || "",
    token: config.mode === "host" ? config.token : "",
    clientId: config.clientId,
    apiUrl: backendUrl,
    connectionError: lastConnectionError,
    ports,
    lanUrls: config.mode === "host"
      ? lanAddresses().flatMap((address) => ports.map((accessPort) => `http://${address}:${accessPort}`))
      : []
  };
}

async function testServerConnection(baseUrl, accessToken = activeToken) {
  const url = normalizeBaseUrl(baseUrl);
  if (!/^https?:\/\//i.test(url)) throw new Error("服务器地址必须以 http:// 或 https:// 开头");
  const response = await fetch(`${url}/api/health`, {
    headers: { "x-inkscript-token": accessToken },
    signal: AbortSignal.timeout(8000)
  });
  if (!response.ok) throw new Error(`服务器连接失败：HTTP ${response.status}`);
  return { ok: true, url };
}

function credentialsPath() {
  return join(app.getPath("userData"), "model-credentials.json");
}

function startupLogPath() {
  return join(app.getPath("userData"), "startup.log");
}

function logStartup(message) {
  try {
    const line = `${new Date().toISOString()} ${String(message)}\n`;
    writeFileSync(startupLogPath(), line, { flag: "a" });
  } catch {}
}

function learningConnectorsPath() {
  return join(app.getPath("userData"), "learning-connectors.json");
}

function learningSettingsPath() {
  return join(app.getPath("userData"), "learning-settings.json");
}

function dramaNewsCachePath() {
  return join(app.getPath("userData"), "drama-news-cache.json");
}

function readCredentialStore() {
  const path = credentialsPath();
  if (!existsSync(path)) return { current: null, providers: [] };
  try {
    return JSON.parse(readFileSync(path, "utf8"));
  } catch {
    return { current: null, providers: [] };
  }
}

function writeCredentialStore(store) {
  writeFileSync(credentialsPath(), JSON.stringify(store, null, 2), "utf8");
}

function publicProvider(provider) {
  const contextWindow = Number(
    provider.contextWindow
    || (/deepseek/i.test(`${provider.id} ${provider.baseUrl}`) ? 1000000 : 128000)
  );
  return {
    id: provider.id,
    name: provider.name,
    baseUrl: provider.baseUrl,
    model: provider.model,
    contextWindow,
    maxOutputTokens: Number(provider.maxOutputTokens || 32768),
    allowInsecureTls: Boolean(provider.allowInsecureTls),
    hasApiKey: Boolean(provider.apiKey),
    current: provider.id === readCredentialStore().current
  };
}

function providerEndpoint(baseUrl) {
  const value = String(baseUrl || "").trim().replace(/\/+$/, "");
  if (!value) throw new Error("API Base URL is required");
  if (/\/chat\/completions$/i.test(value)) return value;
  if (/api\.deepseek\.com$/i.test(value)) return `${value}/chat/completions`;
  if (/api\.openai\.com$/i.test(value)) return `${value}/v1/chat/completions`;
  return `${value}/chat/completions`;
}

function requestJsonEndpoint(endpoint, options = {}) {
  return new Promise((resolve, reject) => {
    const url = new URL(endpoint);
    const body = Buffer.from(JSON.stringify(options.body || {}), "utf8");
    const transport = url.protocol === "http:" ? httpRequest : httpsRequest;
    const request = transport({
      protocol: url.protocol,
      hostname: url.hostname,
      port: url.port || undefined,
      path: `${url.pathname}${url.search}`,
      method: "POST",
      rejectUnauthorized: options.rejectUnauthorized !== false,
      headers: {
        ...options.headers,
        "content-length": body.length
      }
    }, (response) => {
      let text = "";
      response.setEncoding("utf8");
      response.on("data", (chunk) => {
        if (text.length < 2000000) text += chunk;
      });
      response.on("end", () => {
        let json = null;
        try {
          json = text ? JSON.parse(text) : null;
        } catch {
          json = null;
        }
        resolve({
          ok: response.statusCode >= 200 && response.statusCode < 300,
          status: response.statusCode || 0,
          text,
          json
        });
      });
    });
    request.once("error", reject);
    request.setTimeout(options.timeoutMs || 600000, () => request.destroy(new Error("模型请求超时")));
    request.write(body);
    request.end();
  });
}

function decryptProvider(provider) {
  if (!provider?.apiKey) throw new Error("API Key is required");
  if (!safeStorage.isEncryptionAvailable()) throw new Error("System credential encryption is unavailable");
  return {
    ...provider,
    apiKey: safeStorage.decryptString(Buffer.from(provider.apiKey, "base64"))
  };
}

async function requestChatCompletion(provider, messages, options = {}) {
  const endpoint = providerEndpoint(provider.baseUrl);
  const startedAt = Date.now();
  // 503/429 和短时网络抖动会重试；401、400 这类配置或参数错误直接抛给界面。
  const maxAttempts = Math.max(1, Math.min(Number(options.retries) || 3, 4));
  let lastError = null;

  for (let attempt = 0; attempt < maxAttempts; attempt += 1) {
    try {
      const response = await requestJsonEndpoint(endpoint, {
        headers: {
          "content-type": "application/json",
          authorization: `Bearer ${provider.apiKey}`
        },
        body: {
          model: provider.model,
          messages,
          temperature: options.temperature ?? 0.4,
          max_tokens: options.maxTokens || 2400,
          stream: false,
          ...(options.tools ? { tools: options.tools, tool_choice: options.tool_choice || "auto" } : {})
        },
        timeoutMs: options.timeoutMs || 600000,
        rejectUnauthorized: !provider.allowInsecureTls
      });
      const text = response.text;
      const payload = response.json;
      if (!response.ok) {
        const detail = payload?.error?.message || payload?.message || text.slice(0, 500);
        const error = new Error(`模型接口返回 ${response.status}${detail ? `：${detail}` : ""}`);
        error.statusCode = response.status;
        throw error;
      }
      const message = payload?.choices?.[0]?.message || null;
      const content = message?.content
        || payload?.choices?.[0]?.text
        || "";
      const toolCalls = Array.isArray(message?.tool_calls) ? message.tool_calls : [];
      if (!String(content).trim() && toolCalls.length === 0) throw new Error("模型返回了空内容");
      return {
        content: String(content).trim(),
        message,
        toolCalls,
        finishReason: payload?.choices?.[0]?.finish_reason || null,
        usage: payload?.usage || null,
        endpoint,
        latencyMs: Date.now() - startedAt,
        attempts: attempt + 1
      };
    } catch (error) {
      lastError = error;
      if (/self signed certificate/i.test(String(error.message || ""))) {
        throw new Error("检测到自签名证书。请在模型设置中启用“允许自签名证书”后重试");
      }
      const retryableStatus = [408, 409, 429, 500, 502, 503, 504].includes(Number(error.statusCode));
      const retryableNetwork = !error.statusCode || error.code === "ETIMEDOUT" || /socket|network|ECONN|EPIPE|timeout|超时/i.test(String(error.message || ""));
      if (attempt + 1 < maxAttempts && (retryableStatus || retryableNetwork)) {
        await new Promise((resolve) => setTimeout(resolve, 1000 * (attempt + 1)));
        continue;
      }
      if (error.code === "ETIMEDOUT") throw new Error("模型请求超时");
      throw error;
    }
  }
  throw lastError || new Error("模型请求失败");
}

function summarizeToolResult(result) {
  if (!result || typeof result !== "object") return "无返回";
  if (result.error) return `失败：${result.error}`;
  if (Array.isArray(result.files)) return `返回 ${result.files.length} 个文件`;
  if (Array.isArray(result.matches)) return `返回 ${result.matches.length} 条匹配`;
  if (Array.isArray(result.results)) return `返回 ${result.results.length} 条搜索结果`;
  if (Array.isArray(result.skills)) return `返回 ${result.skills.length} 个 Skill`;
  if (result.command) return `已执行：${result.command}`;
  if (typeof result.stdout === "string") {
    return `命令退出码 ${result.exitCode}，输出 ${result.stdout.length} 字符`;
  }
  if (typeof result.output === "string") return `返回 ${result.output.length} 字符`;
  if (typeof result.content === "string") return `返回 ${result.content.length} 字符`;
  return "执行完成";
}

function looksIncomplete(value) {
  const text = String(value || "").trim();
  if (!text) return true;
  const lines = text.split(/\r?\n/).map((line) => line.trim()).filter(Boolean);
  const last = lines.at(-1) || "";
  if (/第\s*\d+\s*集\s*$/.test(last)) return true;
  if (/^\d+\s*[-－]\s*\d+\s+.*$/.test(last) && last.length < 30) return true;
  return !/[。！？!?…”"』】）)]$/.test(last);
}

async function runModelConversation(provider, initialMessages, context) {
  const messages = initialMessages.map((message) => ({ ...message }));
  const executedTools = [];
  let lastUsage = null;
  let totalLatencyMs = 0;
  let finalContent = "";
  let continuationCount = 0;
  const savedOutputs = [];
  const maxModelSteps = 80;
  let lastToolSignature = "";
  let repeatedToolCalls = 0;
  let loopRecoveryUsed = false;
  const maxContinuations = 4;
  const benchmarkDeliveryRequired = Boolean(context.benchmarkDelivery);
  let benchmarkDeliveryToolsUsed = false;
  let benchmarkDeliveryReminderUsed = false;
  let benchmarkExecutionReminderUsed = false;
  let benchmarkNearLimitReminderUsed = false;
  let forceWriteTool = false;
  const benchmarkFormalRoles = [
    { key: "stage1", label: "中文口语化规整稿", pattern: /中文口语化规整稿/ },
    { key: "stage1-report", label: "整理报告", pattern: /整理报告/ },
    { key: "stage2", label: "换皮版", pattern: /换皮版/ },
    { key: "stage2-report", label: "换皮对照表", pattern: /换皮对照表/ }
  ];
  const benchmarkSeenRoles = new Set();
  const responseMaxTokens = Math.min(
    8192,
    Math.max(4096, Number(provider.maxOutputTokens) || 8192)
  );
  const selectedSkillIds = Array.isArray(context.routed?.skillIds) ? context.routed.skillIds : [];
  const requiredSkillReads = selectedSkillIds.includes("script-generation-rules")
    ? ["script-generation-rules"]
    : [];
  if (selectedSkillIds.includes("short-drama-repair-reskin")) {
    const result = await executeToolCall({
      function: {
        name: "read_skill",
        arguments: JSON.stringify({
          id: "short-drama-repair-reskin",
          file: "SKILL.md",
          maxChars: 60000
        })
      }
    }, {
      skillsRoot: context.skillsRoot
    });
    if (result?.ok && result.content && messages[0]?.role === "system") {
      messages[0].content += [
        "",
        "【强制首选 Skill 原文：short-drama-repair-reskin】",
        result.content
      ].join("\n");
    }
  }

  try {
    for (let step = 0; step < maxModelSteps; step += 1) {
      const completion = await requestChatCompletion(provider, messages, {
        tools: toolDefinitions,
        tool_choice: forceWriteTool
          ? { type: "function", function: { name: "write_output_file" } }
          : requiredSkillReads[step]
            ? { type: "function", function: { name: "read_skill" } }
            : "auto",
        maxTokens: responseMaxTokens
      });
      totalLatencyMs += completion.latencyMs;
      lastUsage = completion.usage || lastUsage;
      if (!completion.toolCalls.length) {
        const missingBenchmarkRoles = benchmarkFormalRoles
          .filter((role) => !benchmarkSeenRoles.has(role.key))
          .map((role) => role.label);
        if (
          benchmarkDeliveryRequired
          && (missingBenchmarkRoles.length || !benchmarkDeliveryToolsUsed)
          && step < maxModelSteps - 1
        ) {
          benchmarkDeliveryReminderUsed = true;
          forceWriteTool = true;
          messages.push({ role: "assistant", content: completion.content });
          messages.push({
            role: "user",
            content: [
              "你还没有完成复刻正式交付文件。",
              ...(missingBenchmarkRoles.length
                ? [`缺少：${missingBenchmarkRoles.join("、")}。`]
                : ["尚未检测到写文件或执行脚本工具调用。"]),
              "现在必须调用 write_file / write_output_file / run_command 工具，至少生成这四份正式文件：中文口语化规整稿.docx、整理报告.md、换皮版.docx、换皮对照表.md。",
              "完成后只回复四份文件路径和校验结果，不能只重复正文。"
            ].join("\n")
          });
          continue;
        }
        finalContent = [finalContent, completion.content].filter(Boolean).join("\n\n");
        if (savedOutputs.length) {
          finalContent = [
            finalContent,
            ...savedOutputs.map((item) => `已保存：${item.absolutePath || item.path}`)
          ].filter(Boolean).join("\n\n");
        }
        const scriptMode = context.routed?.mode !== "通用对话";
        const shouldContinue = (
          completion.finishReason === "length"
          || (scriptMode && completion.content.length > 3000 && looksIncomplete(completion.content))
        ) && continuationCount < maxContinuations && step < maxModelSteps - 1;
        if (shouldContinue) {
          continuationCount += 1;
          messages.push({ role: "assistant", content: completion.content });
          messages.push({
            role: "user",
            content: "继续输出。必须从上一句断点继续，不重复已经输出的内容；保持集号、场头和人物行格式，直到本批内容完整结束。"
          });
          continue;
        }
        return {
          content: finalContent,
          usage: lastUsage,
          latencyMs: totalLatencyMs,
          toolCalls: executedTools,
          continuations: continuationCount
        };
      }

      messages.push({
        role: "assistant",
        content: completion.message?.content || "",
        tool_calls: completion.toolCalls
      });
      for (const call of completion.toolCalls) {
        const callText = String(call.function?.arguments || "");
        const toolName = call.function?.name || "";
        const fileWritingCall = isBenchmarkWriteCall(toolName, callText);
        const result = await executeToolCall(call, {
          workspacePath: context.workspacePath,
          skillsRoot: context.skillsRoot,
          outputRoot: context.outputRoot || join(app.getPath("userData"), "outputs"),
          fallbackOutputRoot: context.fallbackOutputRoot || join(app.getPath("userData"), "outputs"),
          conversationId: context.conversation?.id,
          currentContent: completion.message?.content || ""
        });
        executedTools.push({
          id: call.id,
          name: call.function?.name || "unknown",
          arguments: call.function?.arguments || "{}",
          ok: result?.ok !== false,
          summary: summarizeToolResult(result)
        });
        if (benchmarkDeliveryRequired && fileWritingCall && result?.ok !== false) {
          benchmarkDeliveryToolsUsed = true;
          forceWriteTool = false;
          const deliveryText = `${callText}\n${JSON.stringify(result)}`;
          for (const role of benchmarkFormalRoles) {
            if (role.pattern.test(deliveryText)) benchmarkSeenRoles.add(role.key);
          }
        }
        if (call.function?.name === "write_output_file" && result?.ok !== false) {
          const savedPath = result.absolutePath || result.path || "";
          if (!savedOutputs.some((item) => (item.absolutePath || item.path || "") === savedPath)) {
            savedOutputs.push(result);
          }
        }
        messages.push({
          role: "tool",
          tool_call_id: call.id,
          content: JSON.stringify(result)
        });
      }

      if (benchmarkDeliveryRequired && shouldForceBenchmarkWrite({
        executedToolCount: executedTools.length,
        deliveryToolsUsed: benchmarkDeliveryToolsUsed,
        reminderUsed: benchmarkExecutionReminderUsed
      })) {
        benchmarkExecutionReminderUsed = true;
        forceWriteTool = true;
        messages.push({
          role: "user",
          content: [
            "规则读取已经足够，停止继续读取 Skill、检查脚本源码或寻找 Python。",
            "现在直接使用 write_output_file 分批写四份正式文件。",
            "InkScript 墨剧工坊内置 docx 导出和最终压缩包；Python 脚本不可用也必须继续交付。"
          ].join("\n")
        });
        continue;
      }

      if (
        benchmarkDeliveryRequired
        && !benchmarkDeliveryToolsUsed
        && !benchmarkNearLimitReminderUsed
        && step >= maxModelSteps - 10
      ) {
        benchmarkNearLimitReminderUsed = true;
        forceWriteTool = true;
        messages.push({
          role: "user",
          content: "剩余工具步骤不足 10 次。立即开始 write_output_file，不允许再读取文件或执行探测命令。"
        });
        continue;
      }

      if (!benchmarkDeliveryRequired && savedOutputs.some((item) => item.complete)) {
        const savedOutput = savedOutputs.at(-1);
        return {
          content: [
            `文档已保存到：${savedOutput.absolutePath || savedOutput.path || "InkScript 墨剧工坊默认输出目录"}`,
            ...savedOutputs.slice(0, -1).map((item) => `前序批次已保存：${item.absolutePath || item.path}`)
          ].join("\n"),
          usage: lastUsage,
          latencyMs: totalLatencyMs,
          toolCalls: executedTools,
          savedOutput
        };
      }
      const toolSignature = completion.toolCalls.map((call) => (
        `${call.function?.name || "unknown"}:${call.function?.arguments || "{}"}`
      )).join("|");
      if (toolSignature && toolSignature === lastToolSignature) {
        repeatedToolCalls += 1;
      } else {
        lastToolSignature = toolSignature;
        repeatedToolCalls = 0;
      }
      if (repeatedToolCalls >= 2) {
        if (!loopRecoveryUsed) {
          loopRecoveryUsed = true;
          forceWriteTool = true;
          messages.push({
            role: "user",
            content: [
              "检测到连续重复的工具调用，已经停止这条无效路径。",
              "不要再次执行同一命令，也不要搜索 Python 或读取脚本源码。",
              "立即改用 write_output_file 写正式文件；先落盘，再继续后续批次。"
            ].join("\n")
          });
          lastToolSignature = "";
          repeatedToolCalls = 0;
          continue;
        }
        break;
      }
    }
    const finalAttempt = await requestChatCompletion(provider, [
      ...messages,
      {
        role: "user",
        content: "本轮工具预算已用完。请停止调用工具，基于已经完成的步骤直接给出最终答复；不要声称已经保存未保存的文件。"
      }
    ], {
      maxTokens: Math.min(responseMaxTokens, 4096)
    });
    return {
      content: [
        finalAttempt.content || finalContent,
        ...savedOutputs.map((item) => `已保存：${item.absolutePath || item.path}`)
      ].filter(Boolean).join("\n\n") || "本轮已完成，但模型没有返回最终说明。",
      usage: finalAttempt.usage || lastUsage,
      latencyMs: totalLatencyMs + finalAttempt.latencyMs,
      toolCalls: executedTools
    };
  } catch (error) {
    const message = String(error.message || "");
    if (!/tool|function|tools/i.test(message)) throw error;
    const fallback = await requestChatCompletion(provider, initialMessages, { maxTokens: 4096 });
    return {
      content: fallback.content,
      usage: fallback.usage,
      latencyMs: totalLatencyMs + fallback.latencyMs,
      toolCalls: executedTools
    };
  }
}

function roughTokenCount(value) {
  const text = String(value || "");
  const cjk = (text.match(/[\u3400-\u9fff]/g) || []).length;
  const latin = text.replace(/[\u3400-\u9fff]/g, " ").split(/\s+/).filter(Boolean).length;
  return Math.ceil(cjk * 1.05 + latin * 1.3);
}

function extractPersistentUserRequirements(messages) {
  const ignored = /^(继续|确认|对|开始|好了|已上传|保留|再换|B|方案一|方案二|\d+)$/i;
  const instructionPattern = /(需要|要|不要|不能|必须|全部|所有|每句|每集|改成|换成|更改|修改|保留|统一|输出|对话|人名|地名|店名|职业|道具|家具|衣服|颜色|风格|格式|不加|不要加|删除|增加|添加|按照|参考|例如|比如)/;
  const seen = new Set();
  return (messages || [])
    .filter((message) => message.role === "user")
    .map((message) => String(message.content || "").trim())
    .filter((content) => (
      content.length >= 5
      && content.length <= 1500
      && !ignored.test(content)
      && instructionPattern.test(content)
    ))
    .filter((content) => {
      if (seen.has(content)) return false;
      seen.add(content);
      return true;
    })
    .slice(-16);
}

function buildTrainingPrompt(training) {
  if (!training?.examples?.length) return "无已发布的集中训练样本";
  return [
    `当前集中训练版本：${training.version || "未标注"}`,
    ...training.examples.slice(0, 8).map((sample, index) => [
      `示例 ${index + 1}｜${sample.title || sample.id}`,
      `样本类型：${sample.sampleType === "negative" ? "负样本（禁止模仿）" : "正样本"}`,
      `输入：${sample.before || "未记录"}`,
      `标准输出摘要：${sample.after || "未记录"}`,
      `改编推理：${sample.reasoning || "未记录"}`,
      `标签：${Array.isArray(sample.tags) ? sample.tags.join("、") : "无"}`
    ].join("\n"))
  ].join("\n\n");
}

function buildModelMessages(context, userContent, options = {}) {
  const knowledgeText = context.knowledgeHits?.length
    ? context.knowledgeHits
      .slice(0, 3)
      .map((hit) => `- ${hit.title}（${hit.path}）：${hit.snippet || ""}`)
      .join("\n")
    : "无匹配知识库内容";
  const memoryText = context.memoryHits?.length
    ? context.memoryHits
      .slice(0, 5)
      .map((hit) => `- ${hit.title}（${hit.type || "fact"}）：${hit.snippet || ""}`)
      .join("\n")
    : "无匹配长期记忆";
  const attachmentText = context.attachments?.length
    ? context.attachments
      .filter((item) => item.content || item.conversionError)
      .slice(0, 3)
      .map((item) => (
        item.content
          ? `文件：${item.name}\n${item.content}`
          : `文件：${item.name}\n附件读取失败：${item.conversionError}`
      ))
      .join("\n\n")
    : "无附件正文";
  const general = context.routed?.mode === "通用对话";
  const formMode = String(context.conversation?.presetId || "").startsWith("form-");
  const autoMode = ["creation-mode", "overseas-creation-mode"].includes(context.conversation?.presetId);
  const benchmarkOneShot = context.conversation?.presetId === "benchmark-mode"
    && Boolean(context.routed?.benchmarkPolicy?.officialWorkflowRequested);
  const benchmarkDelivery = context.benchmarkDelivery || {};
  const selectedSkillIds = Array.isArray(context.routed?.skillIds) ? context.routed.skillIds : [];
  const mandatoryRules = [];
  if (selectedSkillIds.includes("short-drama-repair-reskin")) {
    mandatoryRules.push(
      "强制首选 Skill：剧本修复与重构（short-drama-repair-reskin v1.0.0）。复刻模式必须优先使用该 Skill，通用 benchmark-analysis 和 benchmark-reskin 只能作为补充。",
      "该 Skill 的总纲已由应用自动注入，不需要重复读取 SKILL.md。不要预先通读 references 目录；只有当前内容确实缺少一条具体规则时，才读取单个参考文件。",
      "不要读取 build_docx.py、sweep_text.py、verify_script.py 的源码，不要搜索磁盘查找 python.exe。InkScript 墨剧工坊已内置 docx 导出和复刻交付打包。",
      "用户发送“阶段一＋阶段二”“阶段一+阶段二”“修复＋换皮”“修复+换皮”时，直接从阶段一执行到阶段二，一步跑到底；不得输出问卷、不得等待用户确认、不得把阶段一和阶段二拆成两次会话。",
      "阶段一输出中文口语化规整稿并补齐可拍画面；阶段二按骨架一根不动、表皮全部换新执行完整换皮，并做格式、场次、人物行、对话改动率和旧名残留自检。",
      ...(benchmarkOneShot ? [
        "本次是复刻模式一步交付，必须使用工具真正生成文件，不能只在聊天中写“已导出”或“已生成”。",
        `复刻交付目录：${benchmarkDelivery.outputRoot || context.outputRoot || "InkScript 墨剧工坊默认输出目录"}`,
        `原始文件：${benchmarkDelivery.sourcePath || "见附件正文"}`,
        "正式交付只保留四份：`《剧名》XX集-中文口语化规整稿.docx`、`《剧名》XX集-整理报告.md`、`《新剧名》XX集-换皮版.docx`、`《新剧名》XX集-换皮对照表.md`。",
        "txt 版本、脚本、rules.json、front/body/appendix 等中间文件都不要作为最终交付物。",
        "直接使用 write_output_file 分批生成四份正式文件，.docx 使用内置导出器。不要把查找 Python 或阅读脚本源码作为前置步骤。",
        "规则读取最多占少量工具调用；开始写文件后按批次推进，任何脚本不可用都只记 SKIP，不得停止交付。",
        "完成后只输出交付清单、实际文件路径和校验结果，不要在最终回复里重复整篇剧本。"
      ] : [
        "如果 Python 校验或导出脚本不可用，继续输出完整正文即可；InkScript 墨剧工坊会自动保存阶段文档和最终文档，不能因为脚本不可用而停止交付。"
      ])
    );
  }
  if (selectedSkillIds.includes("script-generation-rules")) {
    mandatoryRules.push(
      "强制底层 Skill：短剧创作引擎（script-generation-rules）。",
      "本回合开始前必须先调用 read_skill，id 使用 script-generation-rules，file 使用 SKILL.md。只需读取总入口一次，不要循环读取完整 SKILL.md。",
      "需要具体规则时使用 read_skill 的 file 参数读取该 Skill 目录中的 references、templates、corpus 和 tools 文件。",
      "所有选型、设定卡、分集大纲、剧本、审核和重写都必须以该 Skill 为最高创作规则，不得跳过，也不得只凭模型记忆执行。",
      "SKILL.md 较长时，以总入口和当前阶段需要的参考文件为准；不要一次性把整个 corpus 注入上下文。"
    );
  }
  const mandatoryRuleText = mandatoryRules.join("\n");
  const redlineAuditText = context.routed?.redlineAudit
    ? [
      `L0 阻断项：${context.routed.redlineAudit.blockers?.map((item) => item.reason).join("、") || "无"}`,
      `L1 必改项：${context.routed.redlineAudit.rewrites?.map((item) => item.reason).join("、") || "无"}`,
      `L2 慎用项：${context.routed.redlineAudit.cautions?.map((item) => item.reason).join("、") || "无"}`
    ].join("\n")
    : "无自动命中项";
  const workflowText = context.routed?.workflow
    ? buildWorkflowPrompt(context.routed.workflow)
    : "当前为通用对话，不推进创作阶段。";
  const persistentRequirements = extractPersistentUserRequirements(context.messages);
  const persistentRequirementsText = persistentRequirements.length
    ? persistentRequirements.map((item, index) => `${index + 1}. ${item}`).join("\n")
    : "无";
  const trainingText = buildTrainingPrompt(context.trainingContext);
  const benchmarkText = context.routed?.benchmarkPolicy
    ? buildBenchmarkPrompt(context.routed.benchmarkPolicy)
    : "";
  const systemPrompt = general
    ? [
      "你是InkScript 墨剧工坊桌面助手。",
      "直接回答用户的问题，不要套用剧本创作流程，不要主动输出创作问卷。",
      "回答应准确、简洁；不确定时明确说明。",
      "可以使用提供的工具查询时间、天气、文件、网络和系统状态；需要使用工具时直接调用，不得编造工具结果。",
      `当前时间：${new Date().toISOString()}`
    ].join("\n")
    : [
      context.conversation?.presetPrompt || "你是InkScript 墨剧工坊编剧助手。",
      "",
      `当前模式：${context.routed?.mode || "创作模式"}`,
      `本轮已选择 Skills：${selectedSkillIds.join("、") || "无"}`,
      ...(mandatoryRuleText ? [mandatoryRuleText, ""] : []),
      "你必须严格遵守系统提示中的红线、安全要求和用户确认结果。",
      formMode
        ? "表单模式：已经提交的创作参数必须视为锁定事实；不要再次询问表单中已经确认的题材、走向、钩子、反转、男女频、受众、年龄和特殊设定。"
        : autoMode
          ? "自动模式：从用户想法中自动补全必要参数；信息不足时使用明确默认值继续推进，不要输出整张问卷。"
          : "如果信息不足，只询问会改变故事方向的必要问题，不要重复整张问卷。",
      "可以使用文件、搜索、Shell、Web 和 Skill 工具。需要使用工具时直接调用，不得编造工具结果。",
      ...(benchmarkOneShot ? [
        "复刻模式一步交付：InkScript 墨剧工坊会在会话结束后把四份正式交付物放进 `_原文件名` 文件夹并打成 `_原文件名.zip`。",
        "四份正式交付物固定为：1《剧名》XX集-中文口语化规整稿.docx；2《剧名》XX集-整理报告.md；3《新剧名》XX集-换皮版.docx；4《新剧名》XX集-换皮对照表.md。",
        "txt 版本、rules.json、脚本、front/body/appendix 等中间文件只用于生成和校验，不能作为最终交付物。",
        `复刻交付目录：${benchmarkDelivery.outputRoot || context.outputRoot || "InkScript 墨剧工坊默认输出目录"}`,
        `目标交付包：${benchmarkDelivery.zipName || "_原文件名.zip"}`,
        "最终回复只保留这四份文件的路径和校验结果；正文内容应落到文件中，不要重复粘贴整篇剧本。"
      ] : [
        "InkScript 墨剧工坊会自动把本阶段回复保存到客户端安装目录的 log/会话名 文件夹，并按“会话名+创作进度”命名。你不需要询问保存路径，也不需要调用保存工具。直接输出当前阶段完整内容即可。",
        `默认剧本保存目录：${context.outputRoot || "InkScript 墨剧工坊安装目录/log/会话名"}`,
        "每个创作阶段完成后，应用会自动生成一个阶段文档；最终阶段完成后，应用会自动合并生成一份最终文档。不要把保存动作当作阶段任务，也不要因为无法调用 Python 导出而停止输出。",
        "只有用户明确要求“另存到某个路径”时，才调用 save_current_output，并且使用用户提供的绝对路径；用户未指定时保持默认自动保存。"
      ]),
      "红线初筛结果：",
      redlineAuditText,
      "涉及 L0 时必须停止；L1 必须给出合规改写；L2 必须说明控制措施。",
      "",
      "创作流程状态：",
      workflowText,
      ...(benchmarkText ? ["", benchmarkText] : []),
      "",
      "会话固定要求（用户之前明确提出，每轮必须遵守）：",
      persistentRequirementsText,
      "凡用户要求“全部更改、每句都改、不能照搬、所有对话都改”等全量改写时，必须逐句实质改写，不得只换同义虚词后保留原句结构。每批输出后必须做一次“固定要求核对”和“对话变更程度复盘”；未实际改写的句子不得声称已经更改。",
      "",
      "知识库参考：",
      knowledgeText,
      "",
      "长期记忆参考（与当前话题相关的历史卡片，优先遵循其中的用户偏好与已定决策；已推翻的旧卡不会出现在里）：",
      memoryText,
      "",
      "集中训练库（只使用已审核发布的 Gold 样本；不得把样本当成可复制原文）：",
      trainingText,
      "",
      "附件内容：",
      attachmentText
    ].join("\n");
  const historyCandidates = (context.messages || [])
    .filter((message) => message.role === "user" || message.role === "assistant")
    .map((message) => ({ role: message.role, content: message.content }));
  const contextWindow = Number(options.contextWindow || 128000);
  const reservedOutput = Number(options.maxOutputTokens || 32768);
  let budget = Math.max(4000, contextWindow - reservedOutput - roughTokenCount(systemPrompt) - roughTokenCount(userContent) - 8000);
  const history = [];
  for (let index = historyCandidates.length - 1; index >= 0; index -= 1) {
    const message = historyCandidates[index];
    const cost = roughTokenCount(message.content) + 8;
    if (history.length > 0 && cost > budget) break;
    history.unshift(message);
    budget -= cost;
  }
  return [
    { role: "system", content: systemPrompt },
    ...history,
    { role: "user", content: userContent }
  ];
}

async function backendRequest(path, options = {}) {
  const requestId = String(options.requestId || randomUUID());
  const method = options.method || "GET";
  const timeoutMs = Math.max(10000, Number(options.timeoutMs) || 300000);
  const maxAttempts = Math.max(1, Math.min(Number(options.retries) || 4, 5));
  let lastError = null;

  for (let attempt = 0; attempt < maxAttempts; attempt += 1) {
    let response;
    try {
      const baseUrl = await ensureBackendConnection(attempt > 0);
      response = await fetch(`${baseUrl}${path}`, {
        method,
        headers: {
          "x-inkscript-token": activeToken,
          "x-inkscript-client-id": connectionConfig?.clientId || "host",
          "x-inkscript-request-id": requestId,
          ...(options.body === undefined ? {} : { "content-type": "application/json" })
        },
        body: options.body === undefined ? undefined : JSON.stringify(options.body),
        signal: AbortSignal.timeout(timeoutMs)
      });
    } catch (error) {
      lastError = error;
      if (attempt + 1 < maxAttempts) {
        await new Promise((resolve) => setTimeout(resolve, 700 * (2 ** attempt)));
        continue;
      }
      break;
    }

    let text = "";
    try {
      text = await response.text();
    } catch (error) {
      lastError = error;
      if (attempt + 1 < maxAttempts) {
        await new Promise((resolve) => setTimeout(resolve, 700 * (2 ** attempt)));
        continue;
      }
      break;
    }

    let data = null;
    if (text) {
      try {
        data = JSON.parse(text);
      } catch {
        data = { message: text.slice(0, 500) };
      }
    }
    if (response.ok) return data;
    if ([408, 429, 500, 502, 503, 504].includes(response.status) && attempt + 1 < maxAttempts) {
      await new Promise((resolve) => setTimeout(resolve, 900 * (2 ** attempt)));
      continue;
    }
    throw new Error(data?.message || `API request failed: ${response.status}`);
  }

  const message = String(lastError?.message || "");
  if (lastError?.name === "TimeoutError" || /timeout/i.test(message)) {
    throw new Error("主机请求超时，已自动重试仍未完成，请稍后再试");
  }
  throw new Error("无法连接主机服务器，已自动重试并重新查找主机；请检查主机是否在线以及局域网连接");
}

async function prepareModelAssistantReply(request) {
  const match = request.path.match(/^\/api\/conversations\/([^/]+)\/messages$/);
  if (!match || (request.method || "GET") !== "POST") return null;
  const store = readCredentialStore();
  const provider = store.providers.find((item) => item.id === store.current);
  if (!provider) return null;

  let decryptedProvider;
  try {
    decryptedProvider = decryptProvider(provider);
  } catch {
    throw new Error("模型 API 凭证无法解密，请在设置中重新填写并保存 API Key");
  }
  const decrypted = {
    ...decryptedProvider,
    allowInsecureTls: Boolean(
      provider.allowInsecureTls || process.env.INKSCRIPT_ALLOW_INSECURE_TLS === "1"
    )
  };
  const mentionedPaths = extractPathMentions(request.body?.content);
  const attachmentPaths = [
    ...(Array.isArray(request.body?.filePaths) ? request.body.filePaths : []),
    ...mentionedPaths
  ].filter((value, index, values) => value && values.indexOf(value) === index);
  const context = await backendRequest(`/api/conversations/${match[1]}/model-context`, {
    method: "POST",
    body: {
      content: request.body?.content,
      filePaths: attachmentPaths,
      files: connectionConfig?.mode === "client"
        ? inlineKnowledgeFiles(attachmentPaths)
        : undefined
    },
    timeoutMs: 600000
  });
  const documentTitle = conversationDocumentTitle(
    context.conversation,
    context.messages,
    request.body?.content
  );
  context.outputRoot = getConversationOutputRoot(context.conversation, documentTitle);
  const sourcePath = attachmentPaths.find((value) => /\.(txt|docx?|md)$/i.test(String(value || ""))) || "";
  const benchmarkOneShot = context.conversation?.presetId === "benchmark-mode"
    && Boolean(context.routed?.benchmarkPolicy?.officialWorkflowRequested);
  const sourceBase = sourcePath ? basename(sourcePath, extname(sourcePath)) : documentTitle;
  const deliveryName = safeConversationFolder(sourceBase || documentTitle || "复刻项目");
  context.benchmarkDelivery = benchmarkOneShot
    ? {
        outputRoot: context.outputRoot,
        workspacePath: context.conversation?.workspacePath,
        sourcePath,
        root: join(context.outputRoot, `_${deliveryName}`),
        zipName: `_${deliveryName}.zip`,
        startedAt: Date.now()
      }
    : null;
  if (isOutputPathResponse(request.body?.content)) {
    const previousRoot = getConversationOutputRoot(context.conversation, documentTitle);
    const outputRoot = resolveRequestedOutputRoot(request.body.content, context.conversation, documentTitle);
    setConversationOutputRoot(context.conversation?.id, outputRoot);
    const naturalRoot = defaultOutputRoot({ ...context.conversation, title: documentTitle });
    const sourceRoots = [...new Set([previousRoot, naturalRoot])];
    const movedNames = new Set();
    const failedMoves = new Map();
    const exactMove = await moveFilesToRoot(extractArtifactPaths(context.messages), outputRoot);
    for (const item of exactMove.moved) movedNames.add(item.fileName);
    for (const item of exactMove.failed) {
      failedMoves.set(basename(item.path), item.message);
    }
    for (const sourceRoot of sourceRoots) {
      const result = moveArtifactsToRoot(sourceRoot, outputRoot, documentTitle);
      for (const fileName of result.moved) {
        movedNames.add(fileName);
        failedMoves.delete(fileName);
      }
      for (const item of result.failed) {
        if (!movedNames.has(item.fileName)) failedMoves.set(item.fileName, item.message);
      }
    }
    const movedText = movedNames.size
      ? `已移动 ${movedNames.size} 份本会话生成的文件到新目录。`
      : "没有需要移动的本会话生成文件。";
    const moveError = failedMoves.size
      ? `有 ${failedMoves.size} 份文件移动失败，请关闭文件后重试。`
      : "";
    return {
      assistantContent: [
        "保存路径已设置。",
        `后续阶段文档和最终文档将保存到：${outputRoot}`,
        movedText,
        ...(moveError ? [moveError] : []),
        "路径可以直接点击打开。"
      ].join("\n"),
      assistantMetadata: {
        source: "local",
        providerId: provider.id,
        providerName: provider.name,
        model: provider.model,
        pathConfirmed: true,
        outputRoot,
        movedArtifacts: [...movedNames],
        artifactMoveError: failedMoves.size ? moveError : null
      }
    };
  }
  if (context.routed?.directReply) {
    return {
      assistantContent: context.routed.directReply,
      assistantMetadata: {
        source: "local",
        providerId: provider.id,
        providerName: provider.name,
        model: provider.model
      }
    };
  }
  if (context.routed?.formSpec) {
    return {
      assistantContent: context.routed.reply,
      assistantMetadata: {
        source: "local",
        providerId: provider.id,
        providerName: provider.name,
        model: provider.model
      }
    };
  }

  const completion = await runModelConversation(
    decrypted,
    buildModelMessages(context, request.body.content, {
      contextWindow: provider.contextWindow || (provider.id === "deepseek" ? 1000000 : 128000),
      maxOutputTokens: provider.maxOutputTokens || 32768
    }),
    {
      workspacePath: context.conversation?.workspacePath,
      skillsRoot: join(__dirname, "..", "skills"),
      outputRoot: context.outputRoot,
      fallbackOutputRoot: join(app.getPath("userData"), "outputs"),
      conversation: context.conversation,
      benchmarkDelivery: context.benchmarkDelivery
    }
  );
  const stage = context.routed?.workflow?.stage || "requirements";
  const stageLabel = stageLabelFor(context.conversation?.presetId, stage);
  let stageArtifact = null;
  let stageArtifactError = null;
  let deliveryWarning = null;
  if (context.routed?.mode !== "通用对话" && String(completion.content || "").trim()) {
    try {
      const configuredRoot = readOutputRoots()[String(context.conversation?.id || "")]
        || conversationOutputRoots.get(String(context.conversation?.id || ""));
      const stageOutputRoot = getConversationOutputRoot(context.conversation, documentTitle);
      if (benchmarkOneShot) {
        try {
          stageArtifact = await createBenchmarkDeliveryPackage({
            outputRoot: stageOutputRoot,
            workspacePath: context.conversation?.workspacePath,
            completionContent: completion.content,
            sourcePath: sourcePath || context.benchmarkDelivery?.sourcePath,
            documentTitle,
            startedAt: context.benchmarkDelivery?.startedAt || Date.now()
          });
          stageArtifact.pathPrompt = configuredRoot
            ? null
            : {
                defaultPath: stageOutputRoot,
                message: "回复“使用默认路径”使用默认保存位置，或直接发送新的文件夹路径。"
              };
        } catch (deliveryError) {
          deliveryWarning = `复刻交付包生成失败，已回退为阶段文档：${
            deliveryError instanceof Error ? deliveryError.message : String(deliveryError)
          }`;
        }
      }
      if (!stageArtifact) {
        const fileName = stageArtifactName(documentTitle, stageLabel);
        let saved;
        try {
          saved = await writeOutputFile(stageOutputRoot, fileName, completion.content);
        } catch {
          saved = await writeOutputFile(
            join(app.getPath("userData"), "outputs", safeConversationFolder(documentTitle)),
            fileName,
            completion.content
          );
        }
        stageArtifact = {
          title: documentTitle,
          stage,
          stageLabel,
          fileName,
          path: saved.absolutePath,
          relativePath: saved.path,
          deliveryWarning,
          pathPrompt: configuredRoot
            ? null
            : {
                defaultPath: stageOutputRoot,
                message: "回复“使用默认路径”使用默认保存位置，或直接发送新的文件夹路径。"
              }
        };
      }
    } catch (error) {
      stageArtifactError = error instanceof Error ? error.message : String(error);
    }
  }
  return {
    assistantContent: completion.content,
    assistantMetadata: {
      source: "model",
      providerId: provider.id,
      providerName: provider.name,
      model: provider.model,
      usage: completion.usage,
      latencyMs: completion.latencyMs,
      toolCalls: completion.toolCalls,
      stage,
      stageLabel,
      documentTitle,
      stageArtifact,
      stageArtifactError,
      deliveryWarning
    }
  };
}

function readLearningConnectors() {
  const path = learningConnectorsPath();
  if (!existsSync(path)) return [];
  try {
    return JSON.parse(readFileSync(path, "utf8"));
  } catch {
    return [];
  }
}

function writeLearningConnectors(items) {
  writeFileSync(learningConnectorsPath(), JSON.stringify(items, null, 2), "utf8");
}

function readLearningSettings() {
  const path = learningSettingsPath();
  if (!existsSync(path)) return {};
  try {
    return JSON.parse(readFileSync(path, "utf8"));
  } catch {
    return {};
  }
}

function writeLearningSettings(settings) {
  writeFileSync(learningSettingsPath(), JSON.stringify(settings, null, 2), "utf8");
}

function updateLearningSettings(patch) {
  const next = { ...readLearningSettings(), ...patch };
  writeLearningSettings(next);
  return next;
}

function readDramaNewsCache() {
  const path = dramaNewsCachePath();
  if (!existsSync(path)) return null;
  try {
    return JSON.parse(readFileSync(path, "utf8"));
  } catch {
    return null;
  }
}

async function getDramaNews(force = false) {
  const cached = readDramaNewsCache();
  const fetchedAt = cached?.fetchedAt ? new Date(cached.fetchedAt).getTime() : 0;
  if (!force && cached && Date.now() - fetchedAt < 6 * 60 * 60 * 1000) {
    return { ...cached, cached: true };
  }
  const result = await collectDramaNews({ force });
  writeFileSync(dramaNewsCachePath(), JSON.stringify(result, null, 2), "utf8");
  return { ...result, cached: false };
}

function publicConnector(connector) {
  return {
    id: connector.id,
    platform: connector.platform,
    apiUrl: connector.apiUrl,
    itemsPath: connector.itemsPath,
    titleField: connector.titleField,
    summaryField: connector.summaryField,
    scoreField: connector.scoreField,
    fullTextField: connector.fullTextField,
    authType: connector.authType,
    enabled: connector.enabled,
    hasApiKey: Boolean(connector.apiKey)
  };
}

function getByPath(value, path) {
  if (!path) return value;
  return String(path).split(".").reduce((current, key) => current?.[key], value);
}

async function runLearningConnector(connector) {
  if (!connector.apiUrl) throw new Error("API URL is required");
  if (!safeStorage.isEncryptionAvailable()) throw new Error("Credential encryption is unavailable");
  const apiKey = connector.apiKey ? safeStorage.decryptString(Buffer.from(connector.apiKey, "base64")) : "";
  const headers = { accept: "application/json" };
  if (apiKey && connector.authType === "bearer") headers.authorization = `Bearer ${apiKey}`;
  if (apiKey && connector.authType === "x-api-key") headers["x-api-key"] = apiKey;
  const response = await fetch(connector.apiUrl, { headers });
  if (!response.ok) throw new Error(`Learning API failed: ${response.status}`);
  const payload = await response.json();
  const sourceItems = getByPath(payload, connector.itemsPath || "");
  if (!Array.isArray(sourceItems)) throw new Error("Configured items path does not return an array");
  const items = sourceItems.map((item) => ({
    title: getByPath(item, connector.titleField || "title"),
    summary: getByPath(item, connector.summaryField || "summary"),
    metrics: getByPath(item, connector.scoreField || "rank"),
    fullText: getByPath(item, connector.fullTextField || "full_text")
  }));
  const response2 = await fetch(`${backendUrl}/api/learning/analyze`, {
    method: "POST",
    headers: {
      "content-type": "application/json",
      "x-inkscript-token": activeToken,
      "x-inkscript-client-id": connectionConfig?.clientId || "host"
    },
    body: JSON.stringify({
      workspaceId: connector.workspaceId,
      platform: connector.platform,
      items
    })
  });
  if (!response2.ok) throw new Error(`Learning analysis failed: ${response2.status}`);
  return response2.json();
}

async function runPublicDiscovery(workspaceId) {
  if (publicDiscoveryRunning) return publicDiscoveryRunning;

  publicDiscoveryRunning = (async () => {
    const startedAt = new Date().toISOString();
    updateLearningSettings({
      lastWorkspaceId: workspaceId,
      lastAttemptAt: startedAt,
      lastStatus: "running",
      lastError: ""
    });
    try {
      const items = await discoverPublicDramaItems();
      if (!items.length) throw new Error("公开搜索未返回可用短剧信息");
      const response = await fetch(`${backendUrl}/api/learning/analyze`, {
        method: "POST",
        headers: {
          "content-type": "application/json",
          "x-inkscript-token": activeToken,
          "x-inkscript-client-id": connectionConfig?.clientId || "host"
        },
        body: JSON.stringify({
          workspaceId,
          platform: "全网热门短剧",
          items: items.map((item) => ({
            title: item.title,
            summary: item.summary,
            metrics: item.metrics,
            url: item.url,
            discoveryScore: item.discoveryScore,
            rightsStatus: "generated_analysis",
            allowedUse: "full",
            fullText: item.analysisText || item.summary
          }))
        })
      });
      if (!response.ok) throw new Error(`Public discovery analysis failed: ${response.status}`);
      const result = await response.json();
      const previewItems = items.slice(0, 12).map((item) => ({
        title: item.title,
        url: item.url,
        summary: item.summary,
        metrics: item.metrics,
        discoveryScore: item.discoveryScore
      }));
      const currentSettings = readLearningSettings();
      const existingItems = Array.isArray(currentSettings.lastItems)
        ? currentSettings.lastItems
        : [];
      const combinedItems = [...previewItems, ...existingItems].filter((item, index, list) => {
        const key = String(item.url || item.title || "").trim();
        return key && list.findIndex((candidate) => String(candidate.url || candidate.title || "").trim() === key) === index;
      }).slice(0, 30);
      updateLearningSettings({
        lastWorkspaceId: workspaceId,
        lastScanAt: new Date().toISOString(),
        lastResultCount: result.imported.length,
        lastDiscoveredCount: combinedItems.length,
        lastStatus: "success",
        lastError: "",
        lastItems: combinedItems
      });
      return { ...result, discoveredCount: items.length, items: combinedItems };
    } catch (error) {
      updateLearningSettings({
        lastWorkspaceId: workspaceId,
        lastStatus: "error",
        lastError: error.message
      });
      throw error;
    } finally {
      publicDiscoveryRunning = null;
    }
  })();

  return publicDiscoveryRunning;
}

async function defaultWorkspaceId() {
  if (!backendUrl) return null;
  const response = await fetch(`${backendUrl}/api/workspaces`, {
    headers: {
      "x-inkscript-token": activeToken,
      "x-inkscript-client-id": connectionConfig?.clientId || "host"
    }
  });
  if (!response.ok) return null;
  const workspaces = await response.json();
  return workspaces[0]?.id || null;
}

function resolveNodeBinary() {
  const nodeCandidates = process.platform === "win32"
    ? [
      join(process.resourcesPath || "", "resources", "node", "node.exe"),
      join(process.resourcesPath || "", "node", "node.exe")
    ]
    : [
      join(process.resourcesPath || "", "resources", "node", "bin", "node"),
      join(process.resourcesPath || "", "resources", "node", "node"),
      join(process.resourcesPath || "", "node", "bin", "node"),
      join(process.resourcesPath || "", "node", "node")
    ];
  const candidates = [
    process.env.INKSCRIPT_NODE_BIN,
    process.env.npm_node_execpath,
    ...nodeCandidates
  ].filter(Boolean);

  for (const candidate of candidates) {
    if (candidate && existsSync(candidate)) return candidate;
  }

  return process.execPath;
}

async function startBackend() {
  if (!hasSingleInstanceLock) {
    throw new Error("检测到另一个InkScript 墨剧工坊实例正在运行");
  }
  const config = connectionConfig || defaultConnectionConfig();
  activeToken = config.token;
  if (config.mode === "client") {
    backendUrl = normalizeBaseUrl(config.remoteUrl);
    try {
      backendUrl = await discoverRemoteServer(activeToken, backendUrl);
      lastConnectionError = null;
      if (backendUrl !== normalizeBaseUrl(config.remoteUrl)) {
        saveConnectionConfig({ ...config, remoteUrl: backendUrl });
      }
    } catch (error) {
      lastConnectionError = error instanceof Error ? error.message : String(error);
    }
    return backendUrl;
  }

  const smokeLocal = process.env.INKSCRIPT_SMOKE_TEST === "1";
  const backendHost = smokeLocal ? "127.0.0.1" : (config.host || "0.0.0.0");
  let backendPort = smokeLocal ? "0" : String(config.port || ACCESS_BASE_PORT);
  if (!smokeLocal) {
    // 主机升级或异常退出时，旧进程可能还占着端口。先探活；确实是本应用但认证失败，
    // 才清理旧进程，避免误杀局域网里其它服务。
    let selectedPort = null;
    for (const candidatePort of connectionPorts(config)) {
      const localUrl = `http://127.0.0.1:${candidatePort}`;
      if (!await isPortListening(candidatePort)) {
        selectedPort = candidatePort;
        break;
      }
      let authenticated = false;
      for (let attempt = 0; attempt < 2; attempt += 1) {
        if (await probeServerUrl(localUrl, activeToken, 1000)) {
          backendUrl = localUrl;
          lastConnectionError = null;
          return backendUrl;
        }
        await new Promise((resolve) => setTimeout(resolve, 800));
      }
      if (!authenticated && terminateStaleOwnBackend(candidatePort)) {
        await new Promise((resolve) => setTimeout(resolve, 700));
        if (!await isPortListening(candidatePort)) {
          selectedPort = candidatePort;
          break;
        }
      }
    }
    if (!selectedPort) {
      throw new Error(`端口 ${connectionPorts(config).join("、")} 均被占用，请关闭占用的程序或修改主机端口`);
    }
    backendPort = String(selectedPort);
    if (Number(config.port) !== selectedPort) {
      saveConnectionConfig({
        ...config,
        port: selectedPort,
        ports: connectionPorts({ ...config, port: selectedPort })
      });
    }
  }
  return new Promise((resolve, reject) => {
    const serverEntry = join(__dirname, "..", "server", "index.mjs");
    const dataDir = process.env.INKSCRIPT_DESKTOP_DATA_DIR || join(app.getPath("userData"), "data");
    const nodeBin = resolveNodeBinary();
    const useElectronAsNode = nodeBin === process.execPath;

    // 记忆向量通道（可选）：当前模型服务配置了 embeddingModel（或环境变量
    // INKSCRIPT_EMBEDDING_MODEL）才启用，复用其 baseUrl 与凭证注入后端；
    // 未配置时后端自动降级为纯 FTS5 检索，不影响对话。
    const embeddingEnv = {};
    try {
      const store = readCredentialStore();
      const current = store.providers.find((item) => item.id === store.current);
      const embeddingModel = process.env.INKSCRIPT_EMBEDDING_MODEL || current?.embeddingModel;
      if (current && embeddingModel) {
        embeddingEnv.INKSCRIPT_EMBEDDING_BASE_URL = providerEndpoint(current.baseUrl);
        embeddingEnv.INKSCRIPT_EMBEDDING_API_KEY = decryptProvider(current).apiKey;
        embeddingEnv.INKSCRIPT_EMBEDDING_MODEL = embeddingModel;
      }
    } catch {
      // 凭证不可解密时不启用向量通道。
    }

    backendProcess = spawn(nodeBin, [serverEntry], {
      cwd: join(__dirname, ".."),
      stdio: ["ignore", "pipe", "pipe"],
      env: {
        ...process.env,
        ...(useElectronAsNode ? { ELECTRON_RUN_AS_NODE: "1" } : {}),
        INKSCRIPT_DATA_DIR: dataDir,
        INKSCRIPT_TOKEN: activeToken,
        INKSCRIPT_CONNECTION_CONFIG: connectionConfigPath(),
        INKSCRIPT_PORT: backendPort,
        INKSCRIPT_HOST: backendHost,
        ...embeddingEnv
      }
    });
    logStartup(`backend:spawn pid=${backendProcess.pid || "-"} port=${backendPort}`);

    let settled = false;
    const timeout = setTimeout(async () => {
      if (settled) return;

      // stdout 偶尔会比实际监听晚到。超时前再直连一次健康接口，避免误判。
      const candidateUrl = backendPort && backendPort !== "0"
        ? `http://127.0.0.1:${backendPort}`
        : "";
      if (candidateUrl && await probeServerUrl(candidateUrl, activeToken, 1500)) {
        if (settled) return;
        backendUrl = candidateUrl;
        settled = true;
        logStartup(`backend:ready-after-timeout ${candidateUrl}`);
        resolve(backendUrl);
        return;
      }

      settled = true;
      logStartup(`backend:timeout after=${BACKEND_STARTUP_TIMEOUT_MS}ms port=${backendPort}`);
      backendProcess?.kill();
      reject(new Error(`Backend startup timed out after ${BACKEND_STARTUP_TIMEOUT_MS / 1000} seconds`));
    }, BACKEND_STARTUP_TIMEOUT_MS);

    const handleLine = (line) => {
      if (!line.trim()) return;
      try {
        const message = JSON.parse(line);
        if (message.type === "ready" && message.port) {
          backendUrl = `http://127.0.0.1:${message.port}`;
          clearTimeout(timeout);
          settled = true;
          logStartup(`backend:ready ${backendUrl}`);
          resolve(backendUrl);
          return;
        }
        if (message.type === "error") {
          throw new Error(message.message || "Backend error");
        }
      } catch (error) {
        if (!settled) {
          clearTimeout(timeout);
          settled = true;
          reject(error);
        }
      }
    };

    let stdoutBuffer = "";
    backendProcess.stdout.on("data", (chunk) => {
      stdoutBuffer += chunk.toString("utf8");
      const lines = stdoutBuffer.split(/\r?\n/);
      stdoutBuffer = lines.pop() || "";
      lines.forEach(handleLine);
    });
    backendProcess.stderr.on("data", (chunk) => {
      const text = chunk.toString("utf8").trim();
      if (text) logStartup(`backend:stderr ${text.slice(0, 3000)}`);
      console.error("[backend]", text);
    });
    backendProcess.once("exit", (code) => {
      if (!settled) {
        clearTimeout(timeout);
        settled = true;
        logStartup(`backend:exit-before-ready code=${code}`);
        reject(new Error(`Backend exited before it became ready (code ${code})`));
      }
      backendProcess = null;
    });
  });
}

async function createWindow() {
  logStartup("createWindow:start");
  backendReadyPromise = startBackend().catch((error) => {
    lastConnectionError = error instanceof Error ? error.message : String(error);
    logStartup(`backend:error ${lastConnectionError}`);
    return null;
  });
  const headlessSmoke = process.env.INKSCRIPT_SMOKE_HEADLESS === "1";

  mainWindow = new BrowserWindow({
    icon: existsSync(windowIconPath) ? windowIconPath : undefined,
    width: 1440,
    height: 940,
    minWidth: 1080,
    minHeight: 720,
    title: IS_TEST_BUILD ? "InkScript 墨剧工坊（测试版）" : "InkScript 墨剧工坊",
    backgroundColor: "#f3f6f4",
    show: !headlessSmoke,
    webPreferences: {
      preload: join(__dirname, "preload.cjs"),
      // 渲染层不要直接拿 Node 权限。文件、Shell 和网络请求统一走 preload 白名单接口。
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: true,
      webSecurity: true
    }
  });
  mainWindow.webContents.setZoomFactor(UI_ZOOM_FACTOR);

  mainWindow.once("ready-to-show", () => {
    if (!headlessSmoke) mainWindow.show();
  });
  mainWindow.webContents.setWindowOpenHandler(({ url }) => {
    if (/^https?:/i.test(url)) shell.openExternal(url);
    return { action: "deny" };
  });
  mainWindow.webContents.on("did-fail-load", (_event, code, description, validatedUrl) => {
    logStartup(`did-fail-load code=${code} description=${description} url=${validatedUrl}`);
  });
  mainWindow.webContents.on("render-process-gone", (_event, details) => {
    logStartup(`render-process-gone reason=${details.reason} exitCode=${details.exitCode}`);
  });

  if (process.env.INKSCRIPT_SMOKE_TEST === "1") {
    mainWindow.webContents.once("did-finish-load", async () => {
      await new Promise((resolve) => setTimeout(resolve, 900));
      const smokePresetId = process.env.INKSCRIPT_SMOKE_PRESET_ID || "creation-mode";
      const result = await mainWindow.webContents.executeJavaScript(`
        (async () => {
          const bootstrap = await window.inkScript.bootstrap();
          const [projects, knowledge, skills, presets, conversations, workspaces] = await Promise.all([
            window.inkScript.request("/api/projects"),
            window.inkScript.request("/api/knowledge"),
            window.inkScript.request("/api/skills"),
            window.inkScript.request("/api/presets"),
            window.inkScript.request("/api/conversations"),
            window.inkScript.request("/api/workspaces")
          ]);
          const smokeWorkspacePath = ${JSON.stringify(process.env.INKSCRIPT_SMOKE_WORKSPACE_PATH || "")};
          if (smokeWorkspacePath) {
            const workspace = await window.inkScript.request("/api/workspaces", {
              method: "POST",
              body: { path: smokeWorkspacePath }
            });
            if (!workspaces.some((item) => item.id === workspace.id)) workspaces.push(workspace);
          }
          let conversation = conversations[0];
          if (!conversation) {
            const created = await window.inkScript.request("/api/conversations", {
              method: "POST",
              body: { presetId: ${JSON.stringify(smokePresetId)} }
            });
            conversation = { id: created.id };
          }
          const conversationDetail = await window.inkScript.request("/api/conversations/" + conversation.id);
          if (conversationDetail.messages.length <= 1) {
            await window.inkScript.request("/api/conversations/" + conversation.id + "/messages", {
              method: "POST",
              body: { content: "写一个70后女性看的婆媳矛盾，女主隐藏身份，最后不原谅的后悔流短剧" }
            });
          }
          const routedConversation = await window.inkScript.request("/api/conversations/" + conversation.id);
          const currentWorkspace = workspaces[0];
          const workspaceFiles = await window.inkScript.request(
            "/api/workspace/files?workspaceId=" + encodeURIComponent(currentWorkspace.id)
          );
          let learningResult = null;
          let learningError = null;
          let dramaNewsResult = null;
          let dramaNewsError = null;
          let learningLoginStatus = null;
          let learningLoginLaunch = null;
          if (${process.env.INKSCRIPT_SMOKE_DISCOVER === "1" ? "true" : "false"}) {
            try {
              learningResult = await window.inkScript.learning.discover(currentWorkspace.id);
            } catch (error) {
              learningError = error.message;
            }
          }
          if (${process.env.INKSCRIPT_SMOKE_NEWS === "1" ? "true" : "false"}) {
            try {
              dramaNewsResult = await window.inkScript.news.refresh();
            } catch (error) {
              dramaNewsError = error.message;
            }
          }
          if (${process.env.INKSCRIPT_SMOKE_LOGIN_STATUS === "1" ? "true" : "false"}) {
            learningLoginStatus = await window.inkScript.learning.loginStatus();
          }
          if (${process.env.INKSCRIPT_SMOKE_OPEN_LOGIN === "1" ? "true" : "false"}) {
            learningLoginLaunch = await window.inkScript.learning.openLogin(
              ${JSON.stringify(process.env.INKSCRIPT_SMOKE_LOGIN_PLATFORM || "douyin")}
            );
          }
          let job = null;
          if (${process.env.INKSCRIPT_SMOKE_CREATE_JOB === "1" ? "true" : "false"}) {
            const created = await window.inkScript.request("/api/jobs", {
              method: "POST",
              body: { projectId: projects[0].id, type: "next_episode" }
            });
            const deadline = Date.now() + 15000;
            do {
              await new Promise((resolve) => setTimeout(resolve, 250));
              job = await window.inkScript.request("/api/jobs/" + created.jobId);
            } while (job.status !== "completed" && Date.now() < deadline);
          }
          let modelTest = null;
          let modelTestError = null;
          if (${process.env.INKSCRIPT_SMOKE_MODEL_TEST === "1" ? "true" : "false"}) {
            try {
              modelTest = await window.inkScript.models.test({});
            } catch (error) {
              modelTestError = error.message;
            }
          }
          let generalReply = null;
          let generalReplyError = null;
          let weatherReply = null;
          let weatherReplyError = null;
          let toolReply = null;
          let toolReplyError = null;
          let toolCallNames = null;
          if (${process.env.INKSCRIPT_SMOKE_GENERAL_TEST === "1" ? "true" : "false"}) {
            try {
              const testConversation = await window.inkScript.request("/api/conversations", {
                method: "POST",
                body: { presetId: ${JSON.stringify(smokePresetId)} }
              });
              const updated = await window.inkScript.request(
                "/api/conversations/" + testConversation.id + "/messages",
                {
                  method: "POST",
                  body: { content: "你好现在是北京时间几点" }
                }
              );
              generalReply = updated.messages.at(-1)?.content || "";
              if (${process.env.INKSCRIPT_SMOKE_WEATHER_TEST === "1" ? "true" : "false"}) {
                try {
                  const weatherUpdated = await window.inkScript.request(
                    "/api/conversations/" + testConversation.id + "/messages",
                    {
                      method: "POST",
                      body: { content: "现在郑州的气温" }
                    }
                  );
                  weatherReply = weatherUpdated.messages.at(-1)?.content || "";
                } catch (error) {
                  weatherReplyError = error.message;
                }
              }
              if (${process.env.INKSCRIPT_SMOKE_TOOL_TEST === "1" ? "true" : "false"}) {
                try {
                  const toolUpdated = await window.inkScript.request(
                    "/api/conversations/" + testConversation.id + "/messages",
                    {
                      method: "POST",
                      body: {
                        content: "请调用 list_files 工具列出当前工作区文件，最多 10 个，然后用一句话总结。"
                      }
                    }
                  );
                  const assistant = toolUpdated.messages.at(-1);
                  toolReply = assistant?.content || "";
                  toolCallNames = JSON.parse(assistant?.metadata_json || "{}").toolCalls?.map((item) => item.name) || [];
                } catch (error) {
                  toolReplyError = error.message;
                }
              }
              await window.inkScript.request("/api/conversations/" + testConversation.id, {
                method: "PATCH",
                body: { archived: true }
              });
            } catch (error) {
              generalReplyError = error.message;
            }
          }
          return {
            title: document.title,
            hasAppShell: Boolean(document.querySelector(".app-shell")),
            activeView: document.querySelector(".global-rail button.active")?.dataset.view || "unknown",
            hasLearningNavigation: Boolean(document.querySelector('[data-view="learning"]')),
            projectCount: projects.length,
            knowledgeCount: knowledge.length,
            skillCount: skills.length,
            presetCount: presets.length,
            workspaceCount: workspaces.length,
            workspacePath: workspaces.at(-1)?.path || workspaces[0]?.path || null,
            conversationCount: conversations.length,
            selectedSkills: JSON.parse(routedConversation.messages.at(-1).skill_ids_json || "[]"),
            workspaceFileCount: workspaceFiles.length,
            learningDiscoveredCount: learningResult?.discoveredCount ?? null,
            learningImportedCount: learningResult?.imported?.length ?? null,
            learningError,
            dramaNewsHotCount: dramaNewsResult?.hot?.length ?? null,
            dramaNewsInsightCount: dramaNewsResult?.insights?.length ?? null,
            dramaNewsImageCount: dramaNewsResult
              ? [...(dramaNewsResult.hot || []), ...(dramaNewsResult.insights || [])].filter((item) => item.image).length
              : null,
            dramaNewsError,
            learningLoginStatus,
            learningLoginLaunch,
            backendMode: bootstrap.mode,
            jobStatus: job?.status || null,
            jobProgress: job?.progress ?? null,
            jobSteps: job?.steps?.length ?? null,
            modelTestOk: modelTest?.ok ?? null,
            modelTestLatencyMs: modelTest?.latencyMs ?? null,
            modelTestError,
            generalReply,
            generalReplyError,
            weatherReply,
            weatherReplyError,
            toolReply,
            toolReplyError,
            toolCallNames
          };
        })()
      `);
      const screenshotPath = process.env.INKSCRIPT_SMOKE_SCREENSHOT;
      const smokeView = process.env.INKSCRIPT_SMOKE_VIEW;
      if (smokeView) {
        await mainWindow.webContents.executeJavaScript(`
          document.querySelector('[data-view="${smokeView}"]')?.dispatchEvent(
            new MouseEvent("click", { bubbles: true, cancelable: true, view: window })
          )
        `);
        await new Promise((resolve) => setTimeout(resolve, 900));
      }
      if (process.env.INKSCRIPT_SMOKE_WAIT_MS) {
        await new Promise((resolve) => setTimeout(resolve, Number(process.env.INKSCRIPT_SMOKE_WAIT_MS)));
      }
      if (process.env.INKSCRIPT_SMOKE_SETTINGS === "1") {
        await mainWindow.webContents.executeJavaScript(`
          document.querySelector('.settings-row')?.click()
        `);
        await new Promise((resolve) => setTimeout(resolve, 500));
      }
      if (process.env.INKSCRIPT_SMOKE_SETTINGS_TAB) {
        const tabLabel = process.env.INKSCRIPT_SMOKE_SETTINGS_TAB;
        await mainWindow.webContents.executeJavaScript(`
          [...document.querySelectorAll('.settings-tabs button')]
            .find((button) => button.textContent === ${JSON.stringify(tabLabel)})?.click()
        `);
        await new Promise((resolve) => setTimeout(resolve, 500));
      }
      if (process.env.INKSCRIPT_SMOKE_CONTEXT === "1") {
        await mainWindow.webContents.executeJavaScript(`
          document.querySelector('.context-trigger')?.click()
        `);
        await new Promise((resolve) => setTimeout(resolve, 500));
      }
      if (process.env.INKSCRIPT_SMOKE_RELOAD === "1") {
        await new Promise((resolve) => {
          mainWindow.webContents.once("did-finish-load", resolve);
          mainWindow.webContents.reload();
        });
        await new Promise((resolve) => setTimeout(resolve, 900));
      }
      if (screenshotPath) {
        writeFileSync(screenshotPath, (await mainWindow.webContents.capturePage()).toPNG());
      }
      console.log(`SMOKE_RESULT:${JSON.stringify(result)}`);
      app.quit();
    });
  }

  if (isDev) {
    const devUrl = new URL(process.env.VITE_DEV_SERVER_URL);
    if (process.env.INKSCRIPT_SMOKE_VIEW) {
      devUrl.searchParams.set("view", process.env.INKSCRIPT_SMOKE_VIEW);
    }
    await mainWindow.loadURL(devUrl.toString());
  } else {
    await mainWindow.loadFile(join(__dirname, "..", "renderer", "dist", "index.html"), {
      query: process.env.INKSCRIPT_SMOKE_VIEW
        ? { view: process.env.INKSCRIPT_SMOKE_VIEW }
        : undefined
    });
  }
  mainWindow.webContents.setZoomFactor(UI_ZOOM_FACTOR);
  if (!headlessSmoke) {
    mainWindow.show();
    mainWindow.focus();
    logStartup("window:shown");
  }
}

ipcMain.handle("runtime:bootstrap", async () => {
  await waitForBackendReady();
  return {
    apiUrl: backendUrl,
    appVersion: app.getVersion(),
    buildVariant: IS_TEST_BUILD ? "test" : "stable",
    accessBasePort: ACCESS_BASE_PORT,
    discoveryPort: DISCOVERY_PORT,
    platform: process.platform,
    mode: isDev ? "development" : "production",
    connection: connectionInfo()
  };
});

ipcMain.handle("system:info", async () => {
  const paths = systemInfoPaths();
  await Promise.all([
    mkdir(paths.data, { recursive: true }),
    mkdir(paths.logs, { recursive: true }),
    mkdir(paths.backups, { recursive: true }),
    mkdir(paths.diagnostics, { recursive: true }),
    mkdir(paths.outputs, { recursive: true })
  ]);
  return {
    appVersion: app.getVersion(),
    buildVariant: IS_TEST_BUILD ? "test" : "stable",
    accessBasePort: ACCESS_BASE_PORT,
    discoveryPort: DISCOVERY_PORT,
    platform: process.platform,
    mode: isDev ? "development" : "production",
    paths
  };
});

ipcMain.handle("system:openDirectory", async (_event, kind) => {
  const paths = systemInfoPaths();
  const target = paths[String(kind || "")] || paths.userData;
  await mkdir(target, { recursive: true });
  const error = await shell.openPath(target);
  if (error) throw new Error(error);
  return { ok: true, path: target };
});

ipcMain.handle("system:backupNow", async () => {
  const paths = systemInfoPaths();
  await mkdir(paths.backups, { recursive: true });
  const stamp = new Date().toISOString().replace(/[:.]/g, "-");
  const target = join(paths.backups, `backup-${stamp}`);
  await cp(paths.data, target, {
    recursive: true,
    force: false,
    errorOnExist: false
  });
  return { ok: true, path: target };
});

ipcMain.handle("system:exportDiagnostics", async () => {
  const paths = systemInfoPaths();
  await mkdir(paths.diagnostics, { recursive: true });
  const stamp = new Date().toISOString().replace(/[:.]/g, "-");
  const target = join(paths.diagnostics, `diagnostics-${stamp}.json`);
  const connection = connectionInfo();
  const report = {
    generatedAt: new Date().toISOString(),
    appVersion: app.getVersion(),
    buildVariant: IS_TEST_BUILD ? "test" : "stable",
    accessBasePort: ACCESS_BASE_PORT,
    discoveryPort: DISCOVERY_PORT,
    platform: process.platform,
    arch: process.arch,
    mode: isDev ? "development" : "production",
    connection: {
      mode: connection?.mode || "",
      remoteUrl: connection?.remoteUrl || "",
      port: connection?.port || null,
      ports: connection?.ports || []
    },
    versions: {
      node: process.versions.node,
      chrome: process.versions.chrome,
      electron: process.versions.electron
    },
    paths
  };
  await writeFile(target, JSON.stringify(report, null, 2), "utf8");
  return { ok: true, path: target, bytes: Buffer.byteLength(JSON.stringify(report, null, 2)) };
});

ipcMain.handle("connection:get", () => connectionInfo());

ipcMain.handle("connection:test", async (_event, input = {}) => {
  const url = normalizeBaseUrl(input.remoteUrl || input.url);
  const accessToken = normalizeAccessToken(input.token)
    || normalizeAccessToken(activeToken)
    || normalizeAccessToken(readBundledConnectionConfig()?.token);
  if (!url || !accessToken) throw new Error("服务器地址和访问密钥不能为空");
  return testServerConnection(url, accessToken);
});

ipcMain.handle("connection:save", async (_event, input = {}) => {
  const lockedMode = Boolean(
    connectionConfig?.lockedMode || readBundledConnectionConfig()?.lockedMode
  );
  const mode = lockedMode ? "client" : (input.mode === "client" ? "client" : "host");
  const requestedClientId = String(input.clientId || "").trim();
  const existingClientId = String(connectionConfig?.clientId || "").trim();
  const clientId = mode === "client"
    ? requestedClientId || (existingClientId && existingClientId !== "host" ? existingClientId : createClientId())
    : "host";
  const existingToken = normalizeAccessToken(connectionConfig?.token);
  const bundledToken = normalizeAccessToken(readBundledConnectionConfig()?.token);
  const requestedToken = normalizeAccessToken(input.token);
  const next = {
    mode,
    lockedMode,
    host: String(input.host || "0.0.0.0"),
    port: Number(input.port || ACCESS_BASE_PORT),
    ports: connectionPorts({
      ...connectionConfig,
      port: Number(input.port || ACCESS_BASE_PORT),
      ports: input.ports || connectionConfig?.ports
    }),
    remoteUrl: normalizeBaseUrl(input.remoteUrl),
    remoteUrls: Array.isArray(input.remoteUrls)
      ? input.remoteUrls.map(normalizeBaseUrl).filter(Boolean)
      : connectionConfig?.remoteUrls || [],
    clientId,
    token: mode === "client"
      ? bundledToken || existingToken || requestedToken || createAccessToken()
      : requestedToken || existingToken || createAccessToken(),
    tokenVersion: 2
  };
  if (!Number.isInteger(next.port) || next.port < 1024 || next.port > 65535) {
    throw new Error("端口必须在 1024-65535 之间");
  }
  if (!next.token) throw new Error("访问密钥不能为空");
  if (mode === "client") {
    if (!next.remoteUrl) throw new Error("远程服务器地址不能为空");
    await testServerConnection(next.remoteUrl, next.token);
  }
  saveConnectionConfig(next);
  setTimeout(() => {
    app.relaunch();
    app.exit(0);
  }, 300);
  return { restarting: true };
});

ipcMain.handle("models:list", () => {
  const store = readCredentialStore();
  return {
    current: store.current,
    providers: store.providers.map(publicProvider)
  };
});

ipcMain.handle("models:save", (_event, input) => {
  if (!input?.id || !input?.name || !input?.baseUrl || !input?.model) {
    throw new Error("id, name, baseUrl and model are required");
  }
  if (!safeStorage.isEncryptionAvailable()) {
    throw new Error("System credential encryption is unavailable");
  }

  const store = readCredentialStore();
  const existing = store.providers.find((item) => item.id === input.id);
  const encryptedApiKey = input.apiKey
    ? safeStorage.encryptString(input.apiKey).toString("base64")
    : existing?.apiKey;
  if (!encryptedApiKey) throw new Error("API Key is required for a new provider");
  const provider = {
    id: input.id,
    name: input.name,
    baseUrl: input.baseUrl,
    model: input.model,
    contextWindow: Number(input.contextWindow || 128000),
    maxOutputTokens: Number(input.maxOutputTokens || 16384),
    allowInsecureTls: Boolean(input.allowInsecureTls),
    apiKey: encryptedApiKey
  };
  const index = store.providers.findIndex((item) => item.id === provider.id);
  if (index >= 0) store.providers[index] = provider;
  else store.providers.push(provider);
  if (!store.current) store.current = provider.id;
  writeCredentialStore(store);
  return publicProvider(provider);
});

ipcMain.handle("models:select", (_event, providerId) => {
  const store = readCredentialStore();
  if (!store.providers.some((item) => item.id === providerId)) {
    throw new Error("Unknown model provider");
  }
  store.current = providerId;
  writeCredentialStore(store);
  return { current: providerId };
});

ipcMain.handle("models:test", async (_event, input) => {
  const store = readCredentialStore();
  const providerId = input?.id || store.current;
  const existing = store.providers.find((item) => item.id === providerId);
  const baseUrl = String(input?.baseUrl || existing?.baseUrl || "").trim();
  const model = String(input?.model || existing?.model || "").trim();
  const plainApiKey = input?.apiKey
    ? String(input.apiKey)
    : existing
      ? decryptProvider(existing).apiKey
      : "";
  if (!baseUrl) throw new Error("API Base URL is required");
  if (!model) throw new Error("模型名称 is required");
  if (!plainApiKey) throw new Error("API Key is required");

  const result = await requestChatCompletion(
    {
      baseUrl,
      model,
      apiKey: plainApiKey,
      allowInsecureTls: Boolean(
        input?.allowInsecureTls
        || existing?.allowInsecureTls
        || process.env.INKSCRIPT_ALLOW_INSECURE_TLS === "1"
      )
    },
    [
      { role: "system", content: "你是连通性测试助手，只回复 OK。" },
      { role: "user", content: "请回复 OK" }
    ],
    { maxTokens: 16, temperature: 0, timeoutMs: 20000 }
  );
  return {
    ok: true,
    model,
    endpoint: result.endpoint,
    latencyMs: result.latencyMs,
    sample: result.content.slice(0, 80),
    usage: result.usage
  };
});

ipcMain.handle("knowledge:chooseFiles", async () => {
  const result = await dialog.showOpenDialog({
    title: "选择知识库文件",
    properties: ["openFile", "multiSelections"],
    filters: [
      { name: "支持的文档", extensions: ["doc", "docx", "pdf", "xls", "xlsx", "csv", "md", "txt"] },
      { name: "全部文件", extensions: ["*"] }
    ]
  });
  return result.canceled ? [] : result.filePaths;
});

ipcMain.handle("output:saveMessage", async (_event, input) => {
  const content = String(input?.content || "");
  if (!content.trim()) throw new Error("没有可保存的内容");
  const fallbackName = safeConversationFolder(input?.defaultName || "完整剧本");
  const result = await dialog.showSaveDialog({
    title: "保存剧本文档",
    defaultPath: join(app.getPath("documents"), `${fallbackName}.docx`),
    filters: [
      { name: "Word 文档", extensions: ["docx"] },
      { name: "Markdown", extensions: ["md"] },
      { name: "纯文本", extensions: ["txt"] }
    ]
  });
  if (result.canceled || !result.filePath) return null;
  const target = extname(result.filePath)
    ? result.filePath
    : `${result.filePath}.docx`;
  const saved = await writeOutputFile(app.getPath("documents"), target, content);
  return {
    ok: true,
    path: saved.absolutePath,
    name: basename(saved.absolutePath)
  };
});

ipcMain.handle("knowledge:chooseFolder", async () => {
  const result = await dialog.showOpenDialog({
    title: "选择文件夹",
    properties: ["openDirectory", "createDirectory"]
  });
  return result.canceled ? null : result.filePaths[0] || null;
});

ipcMain.handle("files:openPath", async (_event, target) => {
  const requested = String(target || "").trim();
  if (!requested) throw new Error("路径为空");
  let value = requested;
  if (!existsSync(value)) {
    const parent = dirname(value);
    if (parent && parent !== value && existsSync(parent)) {
      value = parent;
    } else {
      throw new Error(`路径不存在：${requested}`);
    }
  }
  if (statSync(value).isDirectory()) {
    const error = await shell.openPath(value);
    if (error) throw new Error(error);
    return { ok: true, path: value, method: "directory" };
  }
  if (process.platform === "win32") {
    try {
      const child = spawn("explorer.exe", [`/select,${value}`], {
        detached: true,
        stdio: "ignore",
        windowsHide: true
      });
      child.unref();
      return { ok: true, path: value, method: "explorer-select" };
    } catch {
      // Fall through to Electron's native file locator.
    }
  }
  shell.showItemInFolder(value);
  return { ok: true, path: value, method: "show-item" };
});

ipcMain.handle("skills:chooseFiles", async () => {
  const result = await dialog.showOpenDialog({
    title: "导入 Skills",
    properties: ["openFile", "multiSelections"],
    filters: [
      { name: "Skill 文件", extensions: ["skills", "md", "markdown", "yaml", "yml"] },
      { name: "全部文件", extensions: ["*"] }
    ]
  });
  return result.canceled ? [] : result.filePaths;
});

ipcMain.handle("learning:list", () => {
  return readLearningConnectors().map(publicConnector);
});

ipcMain.handle("learning:save", (_event, input) => {
  if (!input?.id || !input?.platform) throw new Error("id and platform are required");
  if (!safeStorage.isEncryptionAvailable()) throw new Error("Credential encryption is unavailable");
  const items = readLearningConnectors();
  const existing = items.find((item) => item.id === input.id);
  const connector = {
    id: input.id,
    platform: input.platform,
    apiUrl: input.apiUrl || "",
    itemsPath: input.itemsPath || "",
    titleField: input.titleField || "title",
    summaryField: input.summaryField || "summary",
    scoreField: input.scoreField || "rank",
    fullTextField: input.fullTextField || "full_text",
    authType: input.authType || "bearer",
    enabled: Boolean(input.enabled),
    workspaceId: input.workspaceId || existing?.workspaceId || "",
    apiKey: input.apiKey
      ? safeStorage.encryptString(input.apiKey).toString("base64")
      : existing?.apiKey || ""
  };
  const index = items.findIndex((item) => item.id === connector.id);
  if (index >= 0) items[index] = connector;
  else items.push(connector);
  writeLearningConnectors(items);
  return publicConnector(connector);
});

ipcMain.handle("learning:run", async (_event, input) => {
  const connector = readLearningConnectors().find((item) => item.id === input?.id);
  if (!connector) throw new Error("Learning connector not found");
  return runLearningConnector({ ...connector, workspaceId: input.workspaceId });
});

ipcMain.handle("learning:discover", async (_event, workspaceId) => {
  const targetWorkspaceId = workspaceId || await defaultWorkspaceId();
  if (!targetWorkspaceId) throw new Error("请先选择一个本地工作区");
  return runPublicDiscovery(targetWorkspaceId);
});

ipcMain.handle("learning:openLogin", async (_event, platform) => {
  return createLearningLoginWindow(platform);
});

ipcMain.handle("learning:platforms", () => listLearningPlatforms());

ipcMain.handle("learning:loginStatus", () => getLearningLoginStatus());

ipcMain.handle("learning:state", () => ({
  ...readLearningSettings(),
  running: Boolean(publicDiscoveryRunning)
}));

ipcMain.handle("news:list", () => getDramaNews(false));

ipcMain.handle("news:refresh", () => getDramaNews(true));

ipcMain.handle("api:request", async (_event, request) => {
  await waitForBackendReady();
  if (!request || typeof request.path !== "string" || !request.path.startsWith("/api/")) {
    throw new Error("Invalid API request");
  }

  if (
    connectionConfig?.mode === "client"
    && (request.method || "GET") === "POST"
    && request.path === "/api/knowledge/import"
    && Array.isArray(request.body?.paths)
  ) {
    return backendRequest("/api/knowledge/import-inline", {
      method: "POST",
      body: {
        ...request.body,
        files: inlineKnowledgeFiles(request.body.paths),
        paths: undefined
      },
      timeoutMs: 600000
    });
  }

  let toolReply = null;
  if (
    (request.method || "GET") === "POST"
    && /^\/api\/conversations\/[^/]+\/messages$/.test(request.path)
    && request.body?.content
  ) {
    try {
      const toolResult = await tryLocalToolAnswer(request.body.content);
      if (toolResult) {
        toolReply = {
          assistantContent: toolResult.content,
          assistantMetadata: toolResult.metadata
        };
      }
    } catch (error) {
      toolReply = {
        assistantContent: `天气查询失败：${error.message}`,
        assistantMetadata: { source: "weather_tool_error" }
      };
    }
  }
  const modelReply = toolReply || await prepareModelAssistantReply(request);
  const effectiveRequest = modelReply
    ? {
        ...request,
        body: {
          ...request.body,
          ...modelReply
        }
      }
    : request;
  const response = await backendRequest(effectiveRequest.path, {
    method: effectiveRequest.method,
    body: effectiveRequest.body,
    timeoutMs: 600000
  });
  if (modelReply?.assistantMetadata?.stageArtifact && response?.workflow_json) {
    try {
      const finalArtifact = await writeFinalDocumentIfComplete(response, modelReply);
      if (finalArtifact) {
        response.finalArtifact = finalArtifact;
        const lastAssistant = [...(response.messages || [])]
          .reverse()
          .find((message) => message.role === "assistant");
        if (response.id && lastAssistant?.id) {
          try {
            await backendRequest(
              `/api/conversations/${response.id}/messages/${lastAssistant.id}/metadata`,
              {
                method: "PATCH",
                body: { metadata: { finalArtifact } },
                timeoutMs: 60000
              }
            );
          } catch {
            // The document is already on disk; metadata persistence can retry on the next completion.
          }
        }
      }
    } catch (error) {
      response.artifactError = `最终文档生成失败：${error.message}`;
    }
  }
  return response;
});

app.whenReady().then(async () => {
  Menu.setApplicationMenu(null);
  connectionConfig = loadConnectionConfig();
  activeToken = connectionConfig.token;
  startDiscoveryResponder();
  await createWindow();
  await waitForBackendReady();
  if (connectionConfig.mode === "host" && process.env.INKSCRIPT_SMOKE_TEST !== "1") {
    await startAccessPortRelays();
  }
  if (connectionConfig.mode === "client") {
    startConnectionHeartbeat();
  }
  if (process.env.INKSCRIPT_SMOKE_CONNECTION_ONLY === "1") {
    const health = await testServerConnection(backendUrl, activeToken);
    console.log(`CONNECTION_RESULT:${JSON.stringify({
      mode: connectionConfig.mode,
      url: backendUrl,
      ok: health.ok
    })}`);
    app.quit();
  }
}).catch((error) => {
  console.error(error);
  app.quit();
});

app.on("window-all-closed", () => {
  if (process.platform !== "darwin") app.quit();
});

app.on("before-quit", () => {
  stopAccessPortRelays();
  stopConnectionHeartbeat();
});

app.on("before-quit", () => {
  if (discoveryResponder) {
    try {
      discoveryResponder.close();
    } catch {}
    discoveryResponder = null;
  }
  if (backendProcess && !backendProcess.killed) {
    backendProcess.kill();
  }
});

app.on("activate", () => {
  if (BrowserWindow.getAllWindows().length === 0) createWindow();
});
