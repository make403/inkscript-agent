import Fastify from "fastify";
import cors from "@fastify/cors";
import { createHash, randomUUID } from "node:crypto";
import { cpSync, existsSync, mkdirSync, mkdtempSync, readdirSync, realpathSync, rmSync, statSync } from "node:fs";
import { readFileSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { basename, dirname, extname, isAbsolute, join } from "node:path";
import { createDatabase, logAudit, syncDefinitionFiles } from "./database.mjs";
import { enqueueProjectJob } from "./job-worker.mjs";
import { routeConversationMessage } from "./agent-router.mjs";
import {
  advanceWorkflow,
  createWorkflowState,
  parseWorkflowState
} from "./creation-workflow.mjs";
import {
  createKnowledgeFolder,
  convertFile,
  ensureKnowledgeRoot,
  getKnowledgeMemoryStats,
  importKnowledgeFiles,
  listKnowledgeTree,
  readKnowledgeDocument,
  searchKnowledge
} from "./knowledge-service.mjs";
import {
  createCheckpoint,
  getCheckpointDiff,
  getGitStatus,
  rollbackToCheckpoint
} from "./git-service.mjs";
import { analyzePlatformItems } from "./learning-service.mjs";
import { createPresetService } from "./preset-service.mjs";
import { createSkillRegistry } from "./skill-registry.mjs";
import {
  isDuplicateSkill,
  parseSkillMetadata,
  skillContentHash
} from "./skill-metadata.mjs";
import { listWorkspaceFiles } from "./workspace-files.mjs";
import { captureCompletedProject } from "./project-knowledge.mjs";
import {
  createMemoryEngine,
  ensureMemoryVault,
  readMemoryBootstrap
} from "./memory-service.mjs";
import { embedderFromEnv } from "./memory-embeddings.mjs";
import {
  createTrainingBenchmark,
  createTrainingSampleFromProject,
  getActiveTrainingContext,
  getTrainingSample,
  getTrainingOverview,
  listTrainingBenchmarks,
  listTrainingSamples,
  publishTrainingRelease,
  reviewTrainingSample
} from "./training-service.mjs";
import { importConversationPayload } from "./conversation-transfer.mjs";
import {
  conversationContentError,
  normalizeConversationContent
} from "./conversation-input.mjs";

/*
 * 后端入口负责 HTTP 路由、SQLite 访问和客户端隔离。主进程会通过环境变量传入
 * dataDir、token 和监听地址，所以这个文件不要在模块加载阶段依赖 process.cwd()。
 */
const dataDir = process.env.INKSCRIPT_DATA_DIR;
const token = process.env.INKSCRIPT_TOKEN;
const connectionConfigPath = process.env.INKSCRIPT_CONNECTION_CONFIG
  || (dataDir ? join(dirname(dataDir), "server-connection.json") : "");
const host = process.env.INKSCRIPT_HOST || "127.0.0.1";
const requestedPort = Number(process.env.INKSCRIPT_PORT || 0);

if (!dataDir) throw new Error("INKSCRIPT_DATA_DIR is required");
if (!token) throw new Error("INKSCRIPT_TOKEN is required");

function currentAuthToken() {
  if (connectionConfigPath && existsSync(connectionConfigPath)) {
    try {
      const config = JSON.parse(readFileSync(connectionConfigPath, "utf8"));
      if (config.token) return String(config.token);
    } catch {
      // 配置文件写到一半或权限不足时，退回进程启动时注入的 token。
    }
  }
  return token;
}

const db = createDatabase(dataDir);
const presetService = createPresetService(db);
// 记忆引擎：Markdown 为事实源，SQLite 索引做混合检索（FTS5 + 可选向量）。
// 未配置 embedding 时 embedder 为 null，召回自动降级纯 FTS5，不阻断对话。
const memoryEngine = createMemoryEngine(db, { embedder: embedderFromEnv(process.env) });
const skillRegistry = createSkillRegistry(db, join(process.cwd(), "skills"));
ensureKnowledgeRoot(dataDir);
migrateWorkspaceKnowledgeToGlobal(dataDir);
const app = Fastify({
  logger: false,
  bodyLimit: 200 * 1024 * 1024,
  requestTimeout: 600000,
  connectionTimeout: 600000,
  keepAliveTimeout: 72000
});

function migrateWorkspaceKnowledgeToGlobal(rootDataDir) {
  // 老版本把知识库放在默认工作区里；升级时只复制缺失文件，不删除旧目录。
  const source = join(rootDataDir, "workspaces", "WS-DEFAULT", ".inkScript", "knowledge");
  const target = join(rootDataDir, "knowledge");
  if (!existsSync(source)) return;
  const sourceEntries = readdirSync(source, { withFileTypes: true });
  if (!sourceEntries.length) return;
  cpSync(source, target, {
    recursive: true,
    force: false,
    errorOnExist: false
  });
}

function workspaceBaseDir(workspaceId = "WS-DEFAULT") {
  const workspace = db.prepare("SELECT * FROM workspaces WHERE id = ?").get(workspaceId);
  if (!workspace) throw new Error("Unknown workspace");
  return isAbsolute(workspace.path) ? workspace.path : join(dataDir, workspace.path);
}

function workspaceAgentDir(workspaceId = "WS-DEFAULT") {
  return join(workspaceBaseDir(workspaceId), ".inkScript");
}

function requestClientId(request) {
  const value = String(request.headers["x-inkscript-client-id"] || "host").trim();
  return /^[A-Za-z0-9_-]{1,80}$/.test(value) ? value : "host";
}

function getRequestConversation(db, request, id) {
  return db.prepare(
    "SELECT * FROM conversations WHERE id = ? AND client_id = ?"
  ).get(id, requestClientId(request));
}

async function readAttachmentInfo(filePaths, inlineFiles = []) {
  const textExtensions = new Set([".md", ".markdown", ".txt", ".csv", ".json", ".jsonl"]);
  const sources = [];
  const results = [];
  for (const filePath of Array.isArray(filePaths) ? filePaths : []) {
    if (typeof filePath !== "string" || !existsSync(filePath) || !statSync(filePath).isFile()) continue;
    sources.push({ name: basename(filePath), path: filePath });
  }
  let tempDir = null;
  try {
    if (Array.isArray(inlineFiles) && inlineFiles.length) {
      tempDir = mkdtempSync(join(tmpdir(), "inkScript-attachment-"));
      for (const file of inlineFiles.slice(0, 10)) {
        if (file?.error) {
          results.push({
            name: String(file.name || "attachment.bin"),
            path: "",
            extension: String(file.extension || ""),
            content: "",
            truncated: false,
            conversionError: String(file.error)
          });
          continue;
        }
        const safeName = basename(String(file.name || "attachment.bin"))
          .replace(/[<>:"/\\|?*\u0000-\u001f]/g, "-");
        const data = Buffer.from(String(file.dataBase64 || ""), "base64");
        if (!data.length) continue;
        const path = join(tempDir, safeName);
        writeFileSync(path, data);
        sources.push({ name: safeName, path });
      }
    }
    for (const source of sources.slice(0, 10)) {
      const extension = extname(source.path).toLowerCase();
      let content = "";
      let conversionError = "";
      try {
        content = textExtensions.has(extension)
          ? readFileSync(source.path, "utf8")
          : await convertFile(source.path);
      } catch (error) {
        conversionError = error.message;
      }
      results.push({
        name: source.name,
        path: source.path,
        extension,
        content: String(content || "").slice(0, 200000),
        truncated: String(content || "").length > 200000,
        conversionError
      });
    }
    return results;
  } finally {
    if (tempDir) rmSync(tempDir, { recursive: true, force: true, maxRetries: 5, retryDelay: 50 });
  }
}

async function prepareConversationTurn(db, conversation, content, filePaths, inlineFiles = []) {
  const knowledgeHits = conversation.knowledge_mode === "clean"
    ? []
    : searchKnowledge(dataDir, content);
  let memoryHits = [];
  if (conversation.knowledge_mode !== "clean") {
    try {
      memoryHits = await memoryEngine.recall(
        workspaceBaseDir(conversation.workspace_id || "WS-DEFAULT"),
        content,
        { limit: 4 }
      );
    } catch {
      // 记忆召回是增强项，任何失败都降级为无记忆注入，不阻断对话。
      memoryHits = [];
    }
  }
  const attachmentInfo = await readAttachmentInfo(filePaths, inlineFiles);
  const routed = routeConversationMessage(db, conversation, content, knowledgeHits, attachmentInfo);
  return { knowledgeHits, memoryHits, attachmentInfo, routed };
}

await app.register(cors, {
  origin: false
});

app.addHook("onRequest", async (request, reply) => {
  if (!request.url.startsWith("/api/")) return;
  if (String(request.headers["x-inkscript-token"] || "") !== currentAuthToken()) {
    return reply.code(401).send({ message: "Unauthorized" });
  }
});

app.get("/api/health", async () => ({
  ok: true,
  database: "ready",
  time: new Date().toISOString()
}));

app.get("/api/overview", async (request) => {
  const clientId = requestClientId(request);
  const projectsCount = db.prepare("SELECT COUNT(*) AS count FROM projects").get().count;
  const jobsCount = db.prepare("SELECT COUNT(*) AS count FROM jobs").get().count;
  const knowledgeCount = db.prepare("SELECT COUNT(*) AS count FROM knowledge_sources").get().count;
  const skillCount = db.prepare("SELECT COUNT(*) AS count FROM skills WHERE enabled = 1").get().count;
  const conversationCount = db.prepare(
    "SELECT COUNT(*) AS count FROM conversations WHERE client_id = ?"
  ).get(clientId).count;
  return { projectsCount, jobsCount, knowledgeCount, skillCount, conversationCount };
});

app.get("/api/presets", async () => {
  return presetService.list();
});

app.patch("/api/presets/:id/default", async (request, reply) => {
  const result = presetService.setDefault(request.params.id);
  if (!result) return reply.code(404).send({ message: "Preset not found" });
  return result;
});

app.get("/api/conversations", async (request) => {
  const clientId = requestClientId(request);
  const query = String(request.query.q || "").trim();
  const workspaceId = String(request.query.workspaceId || "").trim();
  const archived = String(request.query.archived || "") === "1";
  const filters = [
    archived ? "c.archived_at IS NOT NULL" : "c.archived_at IS NULL",
    "c.client_id = ?"
  ];
  const params = [clientId];
  if (workspaceId) {
    filters.push("c.workspace_id = ?");
    params.push(workspaceId);
  }
  if (query) {
    filters.push("(c.title LIKE ? OR EXISTS (SELECT 1 FROM messages m WHERE m.conversation_id = c.id AND m.content LIKE ?))");
    params.push(`%${query}%`, `%${query}%`);
  }
  return db.prepare(`
    SELECT c.*, p.name AS preset_name,
      (SELECT content FROM messages m WHERE m.conversation_id = c.id ORDER BY m.created_at DESC LIMIT 1) AS last_message
    FROM conversations c
    JOIN agent_presets p ON p.id = c.preset_id
    WHERE ${filters.join(" AND ")}
    ORDER BY
      CASE WHEN c.pinned_at IS NULL THEN 1 ELSE 0 END,
      c.pinned_at DESC,
      c.updated_at DESC
    LIMIT 50
  `).all(...params);
});

app.post("/api/conversations", async (request, reply) => {
  const clientId = requestClientId(request);
  const requestId = String(request.headers["x-inkscript-request-id"] || "").trim().slice(0, 120);
  if (requestId) {
    const existing = db.prepare(
      "SELECT response_json FROM request_dedup WHERE id = ? AND client_id = ?"
    ).get(requestId, clientId);
    if (existing?.response_json) {
      try {
        return reply.code(201).send(JSON.parse(existing.response_json));
      } catch {
        db.prepare("DELETE FROM request_dedup WHERE id = ? AND client_id = ?").run(requestId, clientId);
      }
    }
  }
  const { presetId } = request.body || {};
  const workspaceId = request.body?.workspaceId || "WS-DEFAULT";
  const preset = presetId
    ? db.prepare("SELECT * FROM agent_presets WHERE id = ?").get(presetId)
    : db.prepare("SELECT * FROM agent_presets WHERE default_enabled = 1 ORDER BY preset_order LIMIT 1").get();
  if (!preset) return reply.code(400).send({ message: "Unknown preset" });
  const selectedPresetId = preset.id;
  const workspace = db.prepare("SELECT id FROM workspaces WHERE id = ?").get(workspaceId);
  if (!workspace) return reply.code(400).send({ message: "Unknown workspace" });

  const id = `CNV-${randomUUID().slice(0, 8).toUpperCase()}`;
  const timestamp = new Date().toISOString();
  const workflow = createWorkflowState(selectedPresetId);
  ensureMemoryVault(workspaceBaseDir(workspaceId));
  db.prepare(`
    INSERT INTO conversations (id, title, preset_id, workspace_id, status, workflow_json, created_at, updated_at, client_id)
    VALUES (?, ?, ?, ?, 'active', ?, ?, ?, ?)
  `).run(id, "新对话", selectedPresetId, workspaceId, JSON.stringify(workflow), timestamp, timestamp, clientId);

  const greeting = selectedPresetId === "benchmark-mode"
    ? "已进入复刻模式。请提供复刻原稿、版权状态和希望替换的元素。"
    : selectedPresetId === "iteration-mode"
      ? "已进入迭代模式。请先手动导入原型剧本，然后输入“对此剧本进行迭代”。"
    : ["form-creation-mode", "form-overseas-creation-mode"].includes(selectedPresetId)
      ? "已进入手动创作模式。输入“开始创作”即可打开创作参数表单；也可以直接输入故事想法。"
      : "已进入创作模式。输入你的想法或题材，我会先识别类型并选择需要的 Skills。";
  const memoryStats = getKnowledgeMemoryStats(dataDir);
  const memoryBootstrap = readMemoryBootstrap(workspaceBaseDir(workspaceId));
  const memoryGreeting = memoryStats.documents
    ? `\n\n已加载当前工作区知识库长期记忆：${memoryStats.documents} 份文档，${memoryStats.chunks} 个知识分块；Markdown 项目卡 ${memoryBootstrap.cards} 张。`
    : `\n\n当前工作区没有知识文档；Markdown 项目卡 ${memoryBootstrap.cards} 张。你可以在设置中导入 Word、PDF、Excel 或剧本文件。`;
  db.prepare(`
    INSERT INTO messages (id, conversation_id, role, content, skill_ids_json, metadata_json, created_at)
    VALUES (?, ?, 'assistant', ?, '[]', '{}', ?)
  `).run(`MSG-${randomUUID().slice(0, 8).toUpperCase()}`, id, `${greeting}${memoryGreeting}`, timestamp);
  logAudit(db, "编剧组长", "conversation.created", "conversation", id, { presetId: selectedPresetId }, clientId);
  const responsePayload = { id, presetId: selectedPresetId, workspaceId, title: "新对话" };
  if (requestId) {
    db.prepare(`
      INSERT INTO request_dedup (id, client_id, response_json, created_at)
      VALUES (?, ?, ?, ?)
      ON CONFLICT(id) DO UPDATE SET
        client_id = excluded.client_id,
        response_json = excluded.response_json,
        created_at = excluded.created_at
    `).run(requestId, clientId, JSON.stringify(responsePayload), new Date().toISOString());
  }
  return reply.code(201).send(responsePayload);
});

app.post("/api/conversations/:id/copy", async (request, reply) => {
  const clientId = requestClientId(request);
  const conversation = getRequestConversation(db, request, request.params.id);
  if (!conversation) return reply.code(404).send({ message: "Conversation not found" });
  const messages = db.prepare(
    "SELECT role, content, skill_ids_json, metadata_json, created_at FROM messages WHERE conversation_id = ? ORDER BY created_at"
  ).all(conversation.id);
  const payload = {
    type: "inkScript-conversation",
    version: 1,
    copiedBy: clientId,
    conversation: {
      id: conversation.id,
      title: conversation.title,
      preset_id: conversation.preset_id,
      workspace_id: conversation.workspace_id,
      knowledge_mode: conversation.knowledge_mode,
      workflow_json: conversation.workflow_json
    },
    messages
  };
  const copiedAt = new Date().toISOString();
  db.prepare(`
    INSERT INTO conversation_clipboard (id, payload_json, copied_by, copied_at)
    VALUES (1, ?, ?, ?)
    ON CONFLICT(id) DO UPDATE SET
      payload_json = excluded.payload_json,
      copied_by = excluded.copied_by,
      copied_at = excluded.copied_at
  `).run(JSON.stringify(payload), clientId, copiedAt);
  logAudit(db, "用户", "conversation.copied", "conversation", conversation.id, {
    copiedAt
  }, clientId);
  return { ok: true, title: conversation.title, copiedAt };
});

app.post("/api/conversations/paste", async (request, reply) => {
  const row = db.prepare(
    "SELECT payload_json, copied_by, copied_at FROM conversation_clipboard WHERE id = 1"
  ).get();
  if (!row?.payload_json) return reply.code(404).send({ message: "主机剪贴板中没有已复制会话" });
  let payload;
  try {
    payload = JSON.parse(row.payload_json);
  } catch {
    return reply.code(400).send({ message: "剪贴板会话数据损坏，请重新复制" });
  }
  try {
    const imported = importConversationPayload(db, requestClientId(request), {
      ...payload,
      copiedBy: row.copied_by,
      copiedAt: row.copied_at
    }, {
      workspaceBaseDir,
      logAudit
    });
    return reply.code(201).send(imported);
  } catch (error) {
    return reply.code(400).send({ message: error.message });
  }
});

app.patch("/api/conversations/:id", async (request, reply) => {
  const clientId = requestClientId(request);
  const conversation = getRequestConversation(db, request, request.params.id);
  if (!conversation) return reply.code(404).send({ message: "Conversation not found" });
  const archived = request.body?.archived;
  const pinned = request.body?.pinned;
  const title = typeof request.body?.title === "string" ? request.body.title.trim() : "";
  const knowledgeMode = request.body?.knowledgeMode;
  const workspaceId = request.body?.workspaceId;
  if (title) {
    db.prepare("UPDATE conversations SET title = ?, updated_at = ? WHERE id = ?").run(
      title.slice(0, 80),
      new Date().toISOString(),
      conversation.id
    );
  }
  if (typeof archived === "boolean") {
    db.prepare("UPDATE conversations SET archived_at = ?, updated_at = ? WHERE id = ?").run(
      archived ? new Date().toISOString() : null,
      new Date().toISOString(),
      conversation.id
    );
  }
  if (typeof pinned === "boolean") {
    db.prepare("UPDATE conversations SET pinned_at = ?, updated_at = ? WHERE id = ?").run(
      pinned ? new Date().toISOString() : null,
      new Date().toISOString(),
      conversation.id
    );
  }
  if (workspaceId) {
    const workspace = db.prepare("SELECT id FROM workspaces WHERE id = ?").get(workspaceId);
    if (!workspace) return reply.code(400).send({ message: "Unknown workspace" });
    db.prepare("UPDATE conversations SET workspace_id = ?, updated_at = ? WHERE id = ?").run(
      workspaceId,
      new Date().toISOString(),
      conversation.id
    );
  }
  if (knowledgeMode === "knowledge" || knowledgeMode === "clean") {
    db.prepare("UPDATE conversations SET knowledge_mode = ?, updated_at = ? WHERE id = ?").run(
      knowledgeMode,
      new Date().toISOString(),
      conversation.id
    );
  }
  logAudit(db, "用户", "conversation.updated", "conversation", conversation.id, {
    archived,
    pinned,
    workspaceId
  }, clientId);
  return db.prepare("SELECT * FROM conversations WHERE id = ? AND client_id = ?").get(conversation.id, clientId);
});

app.delete("/api/conversations/:id", async (request, reply) => {
  const clientId = requestClientId(request);
  const conversation = getRequestConversation(db, request, request.params.id);
  if (!conversation) return reply.code(404).send({ message: "Conversation not found" });
  const remove = db.transaction(() => {
    db.prepare("DELETE FROM messages WHERE conversation_id = ?").run(conversation.id);
    db.prepare("DELETE FROM conversation_checkpoints WHERE conversation_id = ?").run(conversation.id);
    db.prepare("DELETE FROM conversations WHERE id = ? AND client_id = ?").run(conversation.id, clientId);
    logAudit(db, "用户", "conversation.deleted", "conversation", conversation.id, {}, clientId);
  });
  remove();
  return { ok: true };
});

app.patch("/api/conversations/:id/preset", async (request, reply) => {
  const clientId = requestClientId(request);
  const conversation = getRequestConversation(db, request, request.params.id);
  if (!conversation) return reply.code(404).send({ message: "Conversation not found" });
  const preset = db.prepare("SELECT * FROM agent_presets WHERE id = ?").get(request.body?.presetId);
  if (!preset) return reply.code(400).send({ message: "Unknown preset" });
  const timestamp = new Date().toISOString();
  const workflow = createWorkflowState(preset.id);
  db.prepare(
    "UPDATE conversations SET preset_id = ?, workflow_json = ?, updated_at = ? WHERE id = ? AND client_id = ?"
  ).run(preset.id, JSON.stringify(workflow), timestamp, conversation.id, clientId);
  logAudit(db, "用户", "conversation.preset.changed", "conversation", conversation.id, {
    presetId: preset.id
  }, clientId);
  return db.prepare("SELECT * FROM conversations WHERE id = ? AND client_id = ?").get(conversation.id, clientId);
});

app.get("/api/workspaces", async () => {
  return db.prepare("SELECT * FROM workspaces WHERE archived_at IS NULL ORDER BY created_at").all();
});

app.get("/api/workspace/files", async (request) => {
  return listWorkspaceFiles(
    workspaceBaseDir(String(request.query.workspaceId || "WS-DEFAULT")),
    String(request.query.q || "")
  );
});

app.post("/api/workspaces", async (request, reply) => {
  const requestedPath = String(request.body?.path || "").trim();
  if (!requestedPath) return reply.code(400).send({ message: "path is required" });
  if (!existsSync(requestedPath) || !statSync(requestedPath).isDirectory()) {
    return reply.code(400).send({ message: "Workspace folder does not exist" });
  }
  const absolutePath = realpathSync(requestedPath);
  const existing = db.prepare("SELECT * FROM workspaces WHERE path = ?").get(absolutePath);
  if (existing) return existing;

  const name = String(request.body?.name || basename(absolutePath) || "本地工作区").trim();
  const id = `WS-${randomUUID().slice(0, 8).toUpperCase()}`;
  const timestamp = new Date().toISOString();
  const path = absolutePath;
  mkdirSync(join(path, ".inkScript", "knowledge"), { recursive: true });
  mkdirSync(join(path, ".inkScript", "projects"), { recursive: true });
  db.prepare(`
    INSERT INTO workspaces (id, name, path, created_at, updated_at)
    VALUES (?, ?, ?, ?, ?)
  `).run(id, name, path, timestamp, timestamp);
  logAudit(db, "用户", "workspace.created", "workspace", id, { name, path });
  return reply.code(201).send({ id, name, path, created_at: timestamp, updated_at: timestamp });
});

app.get("/api/conversations/:id", async (request, reply) => {
  const clientId = requestClientId(request);
  const conversation = db.prepare(`
    SELECT c.*, p.name AS preset_name, p.description AS preset_description, p.prompt AS preset_prompt
    FROM conversations c
    JOIN agent_presets p ON p.id = c.preset_id
    WHERE c.id = ? AND c.client_id = ?
  `).get(request.params.id, clientId);
  if (!conversation) return reply.code(404).send({ message: "Conversation not found" });
  const messages = db.prepare("SELECT * FROM messages WHERE conversation_id = ? ORDER BY created_at").all(request.params.id);
  return { ...conversation, messages };
});

app.patch("/api/conversations/:id/messages/:messageId/metadata", async (request, reply) => {
  const clientId = requestClientId(request);
  const conversation = getRequestConversation(db, request, request.params.id);
  if (!conversation) return reply.code(404).send({ message: "Conversation not found" });
  const message = db.prepare(
    "SELECT id, metadata_json FROM messages WHERE id = ? AND conversation_id = ?"
  ).get(request.params.messageId, conversation.id);
  if (!message) return reply.code(404).send({ message: "Message not found" });
  const metadataPatch = request.body?.metadata;
  if (!metadataPatch || typeof metadataPatch !== "object" || Array.isArray(metadataPatch)) {
    return reply.code(400).send({ message: "metadata object is required" });
  }
  let metadata = {};
  try {
    metadata = JSON.parse(message.metadata_json || "{}");
  } catch {
    metadata = {};
  }
  const merged = { ...metadata, ...metadataPatch };
  db.prepare("UPDATE messages SET metadata_json = ? WHERE id = ?").run(
    JSON.stringify(merged),
    message.id
  );
  return { ok: true, id: message.id, metadata: merged };
});

app.post("/api/conversations/:id/model-context", async (request, reply) => {
  const clientId = requestClientId(request);
  const contentError = conversationContentError(request.body?.content);
  if (contentError) return reply.code(400).send({ message: contentError });
  const content = normalizeConversationContent(request.body?.content);
  if (!content) return reply.code(400).send({ message: "content is required" });
  const conversation = db.prepare(`
    SELECT c.*, p.name AS preset_name, p.description AS preset_description, p.prompt AS preset_prompt
    FROM conversations c
    JOIN agent_presets p ON p.id = c.preset_id
    WHERE c.id = ? AND c.client_id = ?
  `).get(request.params.id, clientId);
  if (!conversation) return reply.code(404).send({ message: "Conversation not found" });

  const previousMessages = db.prepare(
    "SELECT * FROM messages WHERE conversation_id = ? ORDER BY created_at"
  ).all(conversation.id);
  const { knowledgeHits, memoryHits, attachmentInfo, routed } = await prepareConversationTurn(
    db,
    conversation,
    content,
    request.body?.filePaths,
    request.body?.files
  );
  const trainingContext = routed.general
    ? null
    : getActiveTrainingContext(dataDir, routed.skillIds?.[0]);
  return {
    conversation: {
      id: conversation.id,
      title: conversation.title,
      presetId: conversation.preset_id,
      presetName: conversation.preset_name,
      presetPrompt: conversation.preset_prompt,
      knowledgeMode: conversation.knowledge_mode,
      workspacePath: workspaceBaseDir(conversation.workspace_id || "WS-DEFAULT")
    },
    messages: previousMessages,
    knowledgeHits,
    memoryHits,
    attachments: attachmentInfo,
    trainingContext,
    routed
  };
});

app.post("/api/conversations/:id/messages", async (request, reply) => {
  const clientId = requestClientId(request);
  const requestId = String(request.headers["x-inkscript-request-id"] || "").trim().slice(0, 120);
  const contentError = conversationContentError(request.body?.content);
  if (contentError) return reply.code(400).send({ message: contentError });
  const content = normalizeConversationContent(request.body?.content);
  if (!content) return reply.code(400).send({ message: "content is required" });

  if (requestId) {
    const existing = db.prepare(
      "SELECT response_json FROM request_dedup WHERE id = ? AND client_id = ?"
    ).get(requestId, clientId);
    if (existing?.response_json) {
      try {
        return JSON.parse(existing.response_json);
      } catch {
        db.prepare("DELETE FROM request_dedup WHERE id = ? AND client_id = ?").run(requestId, clientId);
      }
    }
  }

  const conversation = getRequestConversation(db, request, request.params.id);
  if (!conversation) return reply.code(404).send({ message: "Conversation not found" });

  const userMessageId = `MSG-${randomUUID().slice(0, 8).toUpperCase()}`;
  const assistantMessageId = `MSG-${randomUUID().slice(0, 8).toUpperCase()}`;
  const timestamp = new Date().toISOString();
  const { knowledgeHits, memoryHits, attachmentInfo, routed } = await prepareConversationTurn(
    db,
    conversation,
    content,
    request.body?.filePaths,
    request.body?.files
  );
  const assistantContent = String(request.body?.assistantContent || routed.reply || "");
  const workflowInput = routed.formSubmission ? "确认" : content;
  const nextWorkflow = routed.general
    ? parseWorkflowState(conversation.workflow_json, conversation.preset_id)
    : advanceWorkflow(routed.workflow || conversation.workflow_json, workflowInput);
  const assistantMetadata = {
    mode: routed.mode,
    genre: routed.genre,
    workflow: nextWorkflow,
    formSpec: routed.formSpec || null,
    formSubmission: Boolean(routed.formSubmission),
    attachments: attachmentInfo.map((item) => ({ name: item.name, path: item.path })),
    ...(request.body?.assistantMetadata || {})
  };

  const save = db.transaction(() => {
    db.prepare(`
      INSERT INTO messages (id, conversation_id, role, content, skill_ids_json, metadata_json, created_at)
      VALUES (?, ?, 'user', ?, '[]', '{}', ?)
    `).run(userMessageId, conversation.id, content, timestamp);
    db.prepare(`
      INSERT INTO messages (id, conversation_id, role, content, skill_ids_json, metadata_json, created_at)
      VALUES (?, ?, 'assistant', ?, ?, ?, ?)
    `).run(
      assistantMessageId,
      conversation.id,
      assistantContent,
      JSON.stringify(routed.skillIds),
      JSON.stringify(assistantMetadata),
      new Date(Date.now() + 1).toISOString()
    );
    db.prepare("UPDATE conversations SET title = ?, workflow_json = ?, updated_at = ? WHERE id = ?").run(
      conversation.title === "新对话" ? content.slice(0, 24) : conversation.title,
      JSON.stringify(nextWorkflow),
      timestamp,
      conversation.id
    );
    logAudit(db, routed.mode, "conversation.message", "conversation", conversation.id, {
      skillIds: routed.skillIds,
      genre: routed.genre,
      knowledgeHits: knowledgeHits.map((hit) => hit.id)
    }, clientId);
  });
  save();

  let projectKnowledge = null;
  if (!routed.general) {
    const currentConversation = db.prepare("SELECT * FROM conversations WHERE id = ?").get(conversation.id);
    const currentMessages = db.prepare(
      "SELECT * FROM messages WHERE conversation_id = ? ORDER BY created_at"
    ).all(conversation.id);
    try {
      projectKnowledge = captureCompletedProject(
        db,
        workspaceAgentDir(conversation.workspace_id || "WS-DEFAULT"),
        {
          conversation: currentConversation,
          dataDir,
          messages: currentMessages,
          assistantContent,
          workflow: nextWorkflow,
          mode: routed.mode,
          genre: routed.genre
        }
      );
      if (projectKnowledge) {
        logAudit(db, "项目知识库", "project.knowledge.captured", "conversation", conversation.id, projectKnowledge, clientId);
      }
    } catch (error) {
      logAudit(db, "项目知识库", "project.knowledge.failed", "conversation", conversation.id, {
        message: error instanceof Error ? error.message : String(error)
      }, clientId);
    }
  }

  // 长期记忆保存管线（程序化评分/判重，见 memory-service）：失败只记审计，不影响回复。
  let memoryCapture = null;
  try {
    const captureMessages = db.prepare(
      "SELECT * FROM messages WHERE conversation_id = ? ORDER BY created_at"
    ).all(conversation.id);
    memoryCapture = memoryEngine.capture(
      workspaceBaseDir(conversation.workspace_id || "WS-DEFAULT"),
      conversation,
      captureMessages
    );
    if (memoryCapture && (memoryCapture.saved || memoryCapture.queued)) {
      logAudit(db, "长期记忆", "conversation.memory.captured", "conversation", conversation.id, {
        saved: Boolean(memoryCapture.saved),
        updated: Boolean(memoryCapture.updated),
        queued: Boolean(memoryCapture.queued),
        superseded: memoryCapture.superseded || null,
        type: memoryCapture.type,
        score: memoryCapture.score?.total,
        recalled: memoryHits.map((hit) => hit.title)
      }, clientId);
    }
  } catch (error) {
    logAudit(db, "长期记忆", "conversation.memory.failed", "conversation", conversation.id, {
      message: error instanceof Error ? error.message : String(error)
    }, clientId);
  }

  const updated = db.prepare("SELECT * FROM conversations WHERE id = ?").get(conversation.id);
  const messages = db.prepare("SELECT * FROM messages WHERE conversation_id = ? ORDER BY created_at").all(conversation.id);
  const responsePayload = { ...updated, messages, projectKnowledge, memoryCapture };
  if (requestId) {
    db.prepare(`
      INSERT INTO request_dedup (id, client_id, response_json, created_at)
      VALUES (?, ?, ?, ?)
      ON CONFLICT(id) DO UPDATE SET
        client_id = excluded.client_id,
        response_json = excluded.response_json,
        created_at = excluded.created_at
    `).run(requestId, clientId, JSON.stringify(responsePayload), new Date().toISOString());
  }
  return responsePayload;
});

app.get("/api/conversations/:id/memory", async (request, reply) => {
  const conversation = getRequestConversation(db, request, request.params.id);
  if (!conversation) return reply.code(404).send({ message: "Conversation not found" });
  const workspacePath = workspaceBaseDir(conversation.workspace_id);
  const bootstrap = readMemoryBootstrap(workspacePath);
  // recalled：按本会话最近一条用户消息做混合检索（FTS5 + 可选向量），无命中为空数组。
  let recalled = [];
  let memoryStats = null;
  try {
    const lastUser = db.prepare(
      "SELECT content FROM messages WHERE conversation_id = ? AND role = 'user' ORDER BY created_at DESC LIMIT 1"
    ).get(conversation.id);
    const query = String(request.query.q || lastUser?.content || conversation.title || "");
    if (query) recalled = await memoryEngine.recall(workspacePath, query, { limit: 5 });
    memoryStats = memoryEngine.stats(workspacePath);
  } catch {
    recalled = [];
  }
  return {
    vault: bootstrap.vault,
    cards: bootstrap.cards,
    activeContext: bootstrap.activeContext,
    hotIndex: bootstrap.hotIndex,
    memoryIndex: bootstrap.memoryIndex,
    recalled,
    memoryStats
  };
});

app.post("/api/conversations/:id/memory/consolidate", async (request, reply) => {
  const conversation = getRequestConversation(db, request, request.params.id);
  if (!conversation) return reply.code(404).send({ message: "Conversation not found" });
  const workspacePath = workspaceBaseDir(conversation.workspace_id);
  const result = memoryEngine.consolidate(workspacePath);
  logAudit(db, "长期记忆", "conversation.memory.consolidated", "conversation", conversation.id, result, requestClientId(request));
  return { ok: true, ...result, memoryStats: memoryEngine.stats(workspacePath) };
});

app.get("/api/conversations/:id/git", async (request, reply) => {
  const conversation = getRequestConversation(db, request, request.params.id);
  if (!conversation) return reply.code(404).send({ message: "Conversation not found" });
  try {
    const workspacePath = workspaceBaseDir(conversation.workspace_id);
    const status = await getGitStatus(workspacePath);
    const checkpoints = db.prepare(`
      SELECT * FROM conversation_checkpoints
      WHERE conversation_id = ?
      ORDER BY created_at DESC
    `).all(conversation.id);
    return { status, checkpoints };
  } catch (error) {
    return reply.code(400).send({ message: error.message });
  }
});

app.post("/api/conversations/:id/git/checkpoints", async (request, reply) => {
  const clientId = requestClientId(request);
  const conversation = getRequestConversation(db, request, request.params.id);
  if (!conversation) return reply.code(404).send({ message: "Conversation not found" });
  try {
    const checkpoint = await createCheckpoint(
      workspaceBaseDir(conversation.workspace_id),
      String(request.body?.message || "")
    );
    const id = `CP-${randomUUID().slice(0, 8).toUpperCase()}`;
    const createdAt = new Date().toISOString();
    db.prepare(`
      INSERT INTO conversation_checkpoints (id, conversation_id, commit_hash, message, created_at)
      VALUES (?, ?, ?, ?, ?)
    `).run(id, conversation.id, checkpoint.commit, checkpoint.message, createdAt);
    logAudit(db, "Git", "conversation.checkpoint", "conversation", conversation.id, {
      checkpointId: id,
      commit: checkpoint.commit
    }, clientId);
    return reply.code(201).send({ id, ...checkpoint, created_at: createdAt });
  } catch (error) {
    return reply.code(400).send({ message: error.message });
  }
});

app.get("/api/conversations/:id/git/diff", async (request, reply) => {
  const conversation = getRequestConversation(db, request, request.params.id);
  if (!conversation) return reply.code(404).send({ message: "Conversation not found" });
  const checkpoint = db.prepare(
    "SELECT * FROM conversation_checkpoints WHERE id = ? AND conversation_id = ?"
  ).get(request.query.checkpointId, conversation.id);
  if (!checkpoint) return reply.code(404).send({ message: "Checkpoint not found" });
  try {
    return await getCheckpointDiff(workspaceBaseDir(conversation.workspace_id), checkpoint.commit_hash);
  } catch (error) {
    return reply.code(400).send({ message: error.message });
  }
});

app.post("/api/conversations/:id/git/rollback", async (request, reply) => {
  const clientId = requestClientId(request);
  const conversation = getRequestConversation(db, request, request.params.id);
  if (!conversation) return reply.code(404).send({ message: "Conversation not found" });
  const checkpoint = db.prepare(
    "SELECT * FROM conversation_checkpoints WHERE id = ? AND conversation_id = ?"
  ).get(request.body?.checkpointId, conversation.id);
  if (!checkpoint) return reply.code(404).send({ message: "Checkpoint not found" });
  try {
    const status = await rollbackToCheckpoint(
      workspaceBaseDir(conversation.workspace_id),
      checkpoint.commit_hash
    );
    logAudit(db, "Git", "conversation.rollback", "conversation", conversation.id, {
      checkpointId: checkpoint.id,
      commit: checkpoint.commit_hash
    }, clientId);
    return { status };
  } catch (error) {
    return reply.code(400).send({ message: error.message });
  }
});

app.get("/api/projects", async () => db.prepare("SELECT * FROM projects ORDER BY updated_at DESC").all());

app.get("/api/projects/:id", async (request, reply) => {
  const project = db.prepare("SELECT * FROM projects WHERE id = ?").get(request.params.id);
  if (!project) return reply.code(404).send({ message: "Project not found" });
  return project;
});

app.get("/api/jobs", async () => {
  return db.prepare(`
    SELECT j.*, p.title AS project_title
    FROM jobs j
    LEFT JOIN projects p ON p.id = j.project_id
    ORDER BY j.created_at DESC
    LIMIT 30
  `).all();
});

app.get("/api/jobs/:id", async (request, reply) => {
  const job = db.prepare("SELECT * FROM jobs WHERE id = ?").get(request.params.id);
  if (!job) return reply.code(404).send({ message: "Job not found" });
  const steps = db.prepare("SELECT * FROM job_steps WHERE job_id = ? ORDER BY step_index").all(request.params.id);
  return { ...job, steps };
});

app.post("/api/jobs", async (request, reply) => {
  const { projectId, type = "next_episode" } = request.body || {};
  const project = db.prepare("SELECT id FROM projects WHERE id = ?").get(projectId);
  if (!project) return reply.code(400).send({ message: "Unknown project" });
  const jobId = enqueueProjectJob(db, projectId, type);
  return reply.code(201).send({ jobId });
});

app.get("/api/knowledge", async () => db.prepare("SELECT * FROM knowledge_sources ORDER BY id").all());

app.get("/api/knowledge/tree", async (request) => {
  return listKnowledgeTree(
    dataDir,
    String(request.query.path || "")
  );
});

app.post("/api/knowledge/folders", async (request, reply) => {
  const clientId = requestClientId(request);
  try {
    const path = createKnowledgeFolder(
      dataDir,
      request.body?.parentPath || "",
      request.body?.name
    );
    logAudit(db, "用户", "knowledge.folder.created", "knowledge_folder", path, {}, clientId);
    return reply.code(201).send({ path });
  } catch (error) {
    return reply.code(400).send({ message: error.message });
  }
});

app.post("/api/knowledge/import", async (request, reply) => {
  const clientId = requestClientId(request);
  try {
    const results = await importKnowledgeFiles(
      dataDir,
      db,
      request.body || {}
    );
    logAudit(db, "知识管理员", "knowledge.files.imported", "knowledge_import", null, {
      count: results.length,
      targetPath: request.body?.targetPath || "00_inbox"
    }, clientId);
    return reply.code(201).send({ results });
  } catch (error) {
    return reply.code(400).send({ message: error.message });
  }
});

app.post("/api/knowledge/import-inline", async (request, reply) => {
  const clientId = requestClientId(request);
  const files = Array.isArray(request.body?.files) ? request.body.files : [];
  if (!files.length) return reply.code(400).send({ message: "files are required" });
  const tempDir = mkdtempSync(join(tmpdir(), "inkScript-upload-"));
  try {
    const paths = [];
    for (const file of files.slice(0, 50)) {
      const name = basename(String(file.name || "upload.bin"))
        .replace(/[<>:"/\\|?*\u0000-\u001f]/g, "-");
      const data = Buffer.from(String(file.dataBase64 || ""), "base64");
      if (!data.length) continue;
      const target = join(tempDir, name);
      writeFileSync(target, data);
      paths.push(target);
    }
    const results = await importKnowledgeFiles(
      dataDir,
      db,
      {
        paths,
        targetPath: request.body?.targetPath || "知识",
        rightsStatus: request.body?.rightsStatus || "owned",
        allowedUse: request.body?.allowedUse || "full"
      }
    );
    logAudit(db, "知识管理员", "knowledge.files.uploaded", "knowledge_import", null, {
      count: results.length,
      targetPath: request.body?.targetPath || "知识"
    }, clientId);
    return reply.code(201).send({ results });
  } finally {
    rmSync(tempDir, { recursive: true, force: true, maxRetries: 5, retryDelay: 50 });
  }
});

app.get("/api/knowledge/document", async (request, reply) => {
  try {
    return readKnowledgeDocument(
      dataDir,
      String(request.query.path || "")
    );
  } catch (error) {
    return reply.code(404).send({ message: error.message });
  }
});

app.get("/api/knowledge/search", async (request) => {
  return searchKnowledge(
    dataDir,
    String(request.query.q || "")
  );
});

app.post("/api/learning/analyze", async (request, reply) => {
  const clientId = requestClientId(request);
  try {
    const result = await analyzePlatformItems(
      dataDir,
      db,
      request.body || {}
    );
    logAudit(db, "自主学习", "learning.analyzed", "platform", request.body?.platform || null, {
      imported: result.imported.length
    }, clientId);
    return reply.code(201).send(result);
  } catch (error) {
    return reply.code(400).send({ message: error.message });
  }
});

app.post("/api/knowledge", async (request, reply) => {
  const clientId = requestClientId(request);
  const { title, path, rightsStatus = "unknown", allowedUse = "forbidden" } = request.body || {};
  if (!title || !path) return reply.code(400).send({ message: "title and path are required" });

  const id = `KB-${randomUUID().slice(0, 8).toUpperCase()}`;
  const timestamp = new Date().toISOString();
  db.prepare(`
    INSERT INTO knowledge_sources (id, title, path, rights_status, allowed_use, status, metadata_json, created_at, updated_at)
    VALUES (?, ?, ?, ?, ?, 'inbox', '{}', ?, ?)
  `).run(id, title, path, rightsStatus, allowedUse, timestamp, timestamp);
  logAudit(db, "用户", "knowledge.added", "knowledge", id, { title, path }, clientId);
  return reply.code(201).send({ id });
});

app.get("/api/skills", async () => {
  return skillRegistry.list();
});

app.post("/api/skills", async (request, reply) => {
  const clientId = requestClientId(request);
  const name = String(request.body?.name || "").trim();
  const description = String(request.body?.description || "").trim();
  if (!name) return reply.code(400).send({ message: "name is required" });

  const displayName = name.endsWith(".skills") ? name : `${name}.skills`;
  const safeFileName = displayName.replace(/[<>:"/\\|?*\u0000-\u001f]/g, "-");
  const skillsRoot = join(process.cwd(), "skills");
  mkdirSync(skillsRoot, { recursive: true });
  const targetPath = join(skillsRoot, safeFileName);
  if (existsSync(targetPath)) return reply.code(409).send({ message: "Skill file already exists" });

  const id = `custom-${createHash("sha1").update(safeFileName).digest("hex").slice(0, 10)}`;
  const triggers = Array.isArray(request.body?.triggers) && request.body.triggers.length
    ? request.body.triggers
    : [name];
  const stages = Array.isArray(request.body?.stages) && request.body.stages.length
    ? request.body.stages
    : ["selection", "outline", "draft", "review"];
  const body = description || `# ${name}\n\n在这里填写该类型的创作方法、结构要求、禁忌和审核标准。`;
  const content = [
    "---",
    `id: ${id}`,
    `name: ${JSON.stringify(name)}`,
    "version: 1.0.0",
    "kind: knowledge",
    `stage: [${stages.join(", ")}]`,
    `triggers: [${triggers.map((item) => JSON.stringify(item)).join(", ")}]`,
    `enabled: ${request.body?.enabled === false ? "false" : "true"}`,
    "---",
    "",
    body
  ].join("\n");
  writeFileSync(targetPath, content, "utf8");
  syncDefinitionFiles(db, dataDir);
  skillRegistry.invalidate();
  logAudit(db, "用户", "skill.created", "skill", id, { path: targetPath }, clientId);
  return reply.code(201).send({ id, file: safeFileName, path: targetPath });
});

app.post("/api/skills/import", async (request, reply) => {
  const clientId = requestClientId(request);
  const paths = Array.isArray(request.body?.paths) ? request.body.paths : [];
  if (!paths.length) return reply.code(400).send({ message: "paths are required" });
  const skillsRoot = join(process.cwd(), "skills");
  mkdirSync(skillsRoot, { recursive: true });
  const imported = [];
  const skipped = [];

  // 现有技能索引：顶层 .skills 文件的内容哈希 + 解析后的名称，外加 DB 已登记名称。
  const existing = [];
  for (const entry of readdirSync(skillsRoot, { withFileTypes: true })) {
    if (!entry.isFile() || !entry.name.endsWith(".skills")) continue;
    const content = readFileSync(join(skillsRoot, entry.name), "utf8");
    existing.push({
      name: parseSkillMetadata({ fileName: entry.name, content }).name,
      contentHash: skillContentHash(content),
      file: entry.name
    });
  }
  for (const row of db.prepare("SELECT name FROM skills").all()) {
    existing.push({ name: row.name, contentHash: "", file: "" });
  }

  for (const sourcePath of paths) {
    if (!existsSync(sourcePath) || !statSync(sourcePath).isFile()) continue;
    const extension = extname(sourcePath).toLowerCase();
    if (![".skills", ".md", ".markdown", ".yaml", ".yml"].includes(extension)) continue;
    const baseName = basename(sourcePath, extension);
    const rawContent = readFileSync(sourcePath, "utf8");
    const normalized = [".yaml", ".yml"].includes(extension)
      ? `---\n${rawContent}\n---\n`
      : rawContent;
    const candidateMeta = parseSkillMetadata({
      fileName: basename(sourcePath),
      content: normalized
    });
    const dup = isDuplicateSkill(
      { name: candidateMeta.name, contentHash: skillContentHash(normalized) },
      existing
    );
    if (dup.duplicate) {
      skipped.push({ file: basename(sourcePath), reason: dup.reason, matched: dup.matched?.file || dup.matched?.name || "" });
      continue;
    }
    let fileName = extension === ".skills" ? basename(sourcePath) : `${baseName}.skills`;
    let targetPath = join(skillsRoot, fileName);
    let suffix = 2;
    while (existsSync(targetPath)) {
      fileName = `${baseName}-${suffix}.skills`;
      targetPath = join(skillsRoot, fileName);
      suffix += 1;
    }
    writeFileSync(targetPath, normalized, "utf8");
    existing.push({ name: candidateMeta.name, contentHash: skillContentHash(normalized), file: fileName });
    imported.push(fileName);
  }

  syncDefinitionFiles(db, dataDir);
  skillRegistry.invalidate();
  logAudit(db, "用户", "skill.imported", "skill", null, { files: imported, skipped }, clientId);
  return reply.code(201).send({ imported, skipped });
});

app.patch("/api/skills/:id", async (request, reply) => {
  const clientId = requestClientId(request);
  const skill = db.prepare("SELECT * FROM skills WHERE id = ?").get(request.params.id);
  if (!skill) return reply.code(404).send({ message: "Skill not found" });
  const enabled = request.body?.enabled ? 1 : 0;
  db.prepare("UPDATE skills SET enabled = ?, updated_at = ? WHERE id = ?").run(enabled, new Date().toISOString(), request.params.id);
  skillRegistry.invalidate();
  logAudit(db, "用户", "skill.toggled", "skill", request.params.id, { enabled: Boolean(enabled) }, clientId);
  return { id: request.params.id, enabled: Boolean(enabled) };
});

app.get("/api/training/overview", async (request) => {
  return getTrainingOverview(db, dataDir);
});

app.get("/api/training/samples", async (request) => {
  return listTrainingSamples(db, {
    status: request.query.status,
    skillId: request.query.skillId,
    clientId: request.query.clientId,
    limit: request.query.limit
  });
});

app.get("/api/training/samples/:id", async (request, reply) => {
  const sample = getTrainingSample(db, request.params.id);
  if (!sample) return reply.code(404).send({ message: "Training sample not found" });
  return sample;
});

app.post("/api/training/samples", async (request, reply) => {
  try {
    const sample = createTrainingSampleFromProject(db, dataDir, {
      ...request.body,
      clientId: requestClientId(request)
    });
    return reply.code(201).send(sample);
  } catch (error) {
    return reply.code(400).send({ message: error.message });
  }
});

app.patch("/api/training/samples/:id/review", async (request, reply) => {
  if (requestClientId(request) !== "host") {
    return reply.code(403).send({ message: "Only the host can review training samples" });
  }
  try {
    return reviewTrainingSample(db, dataDir, request.params.id, {
      ...request.body,
      reviewer: request.body?.reviewer || "主编"
    });
  } catch (error) {
    return reply.code(400).send({ message: error.message });
  }
});

app.post("/api/training/releases", async (request, reply) => {
  if (requestClientId(request) !== "host") {
    return reply.code(403).send({ message: "Only the host can publish training releases" });
  }
  try {
    return reply.code(201).send(publishTrainingRelease(db, dataDir, request.body || {}));
  } catch (error) {
    return reply.code(400).send({ message: error.message });
  }
});

app.get("/api/training/benchmarks", async (request, reply) => {
  try {
    return listTrainingBenchmarks(db, request.query.skillId || "script-generation-rules");
  } catch (error) {
    return reply.code(400).send({ message: error.message });
  }
});

app.post("/api/training/benchmarks", async (request, reply) => {
  if (requestClientId(request) !== "host") {
    return reply.code(403).send({ message: "Only the host can edit training benchmarks" });
  }
  try {
    return reply.code(201).send(createTrainingBenchmark(db, request.body || {}));
  } catch (error) {
    return reply.code(400).send({ message: error.message });
  }
});

app.get("/api/audit", async (request) => {
  return db.prepare(
    "SELECT * FROM audit_logs WHERE client_id = ? ORDER BY id DESC LIMIT 50"
  ).all(requestClientId(request));
});

await app.listen({ host, port: requestedPort, backlog: 511 });
const address = app.server.address();
const port = typeof address === "object" && address ? address.port : requestedPort;

process.stdout.write(`${JSON.stringify({ type: "ready", port })}\n`);

async function shutdown() {
  await app.close();
  db.close();
  process.exit(0);
}

process.on("SIGINT", shutdown);
process.on("SIGTERM", shutdown);
