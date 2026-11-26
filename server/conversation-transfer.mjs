import { randomUUID } from "node:crypto";
import { createWorkflowState } from "./creation-workflow.mjs";
import { ensureMemoryVault } from "./memory-service.mjs";

/*
 * 会话复制用于跨客户机粘贴。导入时会重新生成会话和消息主键，
 * 原 client_id 不会带过去，避免两个客户机互相覆盖同一份会话。
 */
export function importConversationPayload(db, clientId, payload = {}, options = {}) {
  const source = payload.conversation || {};
  const sourceMessages = Array.isArray(payload.messages) ? payload.messages : [];
  const requestedPresetId = String(source.preset_id || "");
  const preset = (
    requestedPresetId
      ? db.prepare("SELECT * FROM agent_presets WHERE id = ?").get(requestedPresetId)
      : null
  ) || db.prepare("SELECT * FROM agent_presets WHERE default_enabled = 1 ORDER BY preset_order LIMIT 1").get();
  if (!preset) throw new Error("No agent preset available for copied conversation");

  const requestedWorkspaceId = String(source.workspace_id || "");
  const workspaceId = requestedWorkspaceId
    && db.prepare("SELECT id FROM workspaces WHERE id = ?").get(requestedWorkspaceId)
    ? requestedWorkspaceId
    : "WS-DEFAULT";
  const timestamp = new Date().toISOString();
  const id = `CNV-${randomUUID().slice(0, 8).toUpperCase()}`;
  const title = `${String(source.title || "复制会话").trim() || "复制会话"}（副本）`;
  const workflow = (() => {
    try {
      return JSON.stringify(JSON.parse(source.workflow_json || "{}"));
    } catch {
      return JSON.stringify(createWorkflowState(preset.id));
    }
  })();
  const insertConversation = db.prepare(`
    INSERT INTO conversations (
      id, title, preset_id, workspace_id, status, workflow_json,
      knowledge_mode, created_at, updated_at, client_id
    ) VALUES (?, ?, ?, ?, 'active', ?, ?, ?, ?, ?)
  `);
  const insertMessage = db.prepare(`
    INSERT INTO messages (
      id, conversation_id, role, content, skill_ids_json, metadata_json, created_at
    ) VALUES (?, ?, ?, ?, ?, ?, ?)
  `);
  const transaction = db.transaction(() => {
    if (typeof options.workspaceBaseDir === "function") {
      ensureMemoryVault(options.workspaceBaseDir(workspaceId));
    }
    insertConversation.run(
      id,
      title,
      preset.id,
      workspaceId,
      workflow,
      source.knowledge_mode === "clean" ? "clean" : "knowledge",
      timestamp,
      timestamp,
      clientId
    );
    sourceMessages.slice(0, 2000).forEach((message, index) => {
      let metadata = {};
      try {
        metadata = JSON.parse(message.metadata_json || "{}");
      } catch {
        metadata = {};
      }
      delete metadata.stageArtifact;
      delete metadata.finalArtifact;
      delete metadata.pathConfirmed;
      delete metadata.outputRoot;
      delete metadata.attachments;
      insertMessage.run(
        `MSG-${randomUUID().slice(0, 8).toUpperCase()}`,
        id,
        message.role === "user" ? "user" : "assistant",
        String(message.content || ""),
        String(message.skill_ids_json || "[]"),
        JSON.stringify(metadata),
        new Date(Date.now() + index).toISOString()
      );
    });
  });
  transaction();
  if (typeof options.logAudit === "function") {
    options.logAudit(db, "用户", "conversation.pasted", "conversation", id, {
      sourceConversationId: source.id || null,
      copiedBy: payload.copiedBy || null
    }, clientId);
  }
  return {
    id,
    title,
    presetId: preset.id,
    workspaceId,
    messages: db.prepare(
      "SELECT * FROM messages WHERE conversation_id = ? ORDER BY created_at"
    ).all(id)
  };
}
