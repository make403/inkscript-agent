import test from "node:test";
import assert from "node:assert/strict";
import { mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { createDatabase } from "./database.mjs";
import { importConversationPayload } from "./conversation-transfer.mjs";

test("copied conversations import under the destination client", () => {
  const root = mkdtempSync(join(tmpdir(), "inkScript-copy-"));
  const db = createDatabase(root);
  const timestamp = new Date().toISOString();
  try {
    db.prepare(`
      INSERT INTO conversations (
        id, title, preset_id, workspace_id, status, workflow_json,
        created_at, updated_at, client_id, knowledge_mode
      ) VALUES (?, ?, ?, ?, 'active', '{}', ?, ?, 'host', 'knowledge')
    `).run("CNV-SOURCE", "源会话", "creation-mode", "WS-DEFAULT", timestamp, timestamp);
    db.prepare(`
      INSERT INTO messages (
        id, conversation_id, role, content, skill_ids_json, metadata_json, created_at
      ) VALUES (?, ?, 'user', ?, '[]', ?, ?)
    `).run(
      "MSG-SOURCE",
      "CNV-SOURCE",
      "测试复制内容",
      JSON.stringify({ stageArtifact: { path: "D:\\old.docx" }, tags: ["测试"] }),
      timestamp
    );

    const imported = importConversationPayload(db, "CLI-B", {
      conversation: {
        id: "CNV-SOURCE",
        title: "源会话",
        preset_id: "creation-mode",
        workspace_id: "WS-DEFAULT",
        knowledge_mode: "knowledge",
        workflow_json: "{}"
      },
      messages: db.prepare("SELECT * FROM messages WHERE conversation_id = ?").all("CNV-SOURCE")
    });
    assert.notEqual(imported.id, "CNV-SOURCE");
    assert.equal(imported.title, "源会话（副本）");
    assert.equal(imported.messages[0].content, "测试复制内容");
    const metadata = JSON.parse(imported.messages[0].metadata_json);
    assert.equal(metadata.stageArtifact, undefined);
    assert.deepEqual(metadata.tags, ["测试"]);
    assert.equal(
      db.prepare("SELECT client_id FROM conversations WHERE id = ?").get(imported.id).client_id,
      "CLI-B"
    );
  } finally {
    db.close();
    rmSync(root, { recursive: true, force: true, maxRetries: 10, retryDelay: 50 });
  }
});
