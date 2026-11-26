import test from "node:test";
import assert from "node:assert/strict";
import { mkdtempSync, readdirSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { createDatabase, customSkillFromMarkdown } from "./database.mjs";

test("database migrations and seed", () => {
  const dir = mkdtempSync(join(tmpdir(), "inkScript-db-"));
  try {
    const db = createDatabase(dir);
    const project = db.prepare("SELECT * FROM projects WHERE id = 'PRJ-000001'").get();
    assert.equal(project.title, "你家那顿饭，我不再做了");
    assert.equal(project.progress, 72);
    assert.equal(db.prepare("SELECT COUNT(*) AS count FROM knowledge_sources").get().count, 6);
    assert.ok(db.prepare("SELECT COUNT(*) AS count FROM skills").get().count >= 16);
    const generationRules = db.prepare("SELECT * FROM skills WHERE id = 'script-generation-rules'").get();
    assert.equal(generationRules.name, "短剧创作引擎");
    assert.equal(generationRules.version, "1.0.0");
    assert.equal(
      db.prepare("SELECT version FROM skills WHERE id = 'short-drama-repair-reskin'").get().version,
      "1.0.0"
    );
    assert.equal(db.prepare("SELECT COUNT(*) AS count FROM agent_presets").get().count, 6);
    assert.equal(
      db.prepare("SELECT name FROM agent_presets WHERE id = 'iteration-mode'").get().name,
      "迭代模式"
    );
    assert.deepEqual(
      db.prepare("SELECT id FROM agent_presets ORDER BY preset_order").all().map((item) => item.id),
      [
        "benchmark-mode",
        "iteration-mode",
        "creation-mode",
        "form-creation-mode",
        "overseas-creation-mode",
        "form-overseas-creation-mode"
      ]
    );
    assert.equal(db.prepare("SELECT COUNT(*) AS count FROM workspaces").get().count, 1);
    assert.equal(readdirSync(join(dir, "backups")).length, 1);
    const conversationColumns = db.prepare("PRAGMA table_info(conversations)").all().map((item) => item.name);
    const auditColumns = db.prepare("PRAGMA table_info(audit_logs)").all().map((item) => item.name);
    assert.ok(conversationColumns.includes("client_id"));
    assert.ok(auditColumns.includes("client_id"));
    assert.equal(
      db.prepare("SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'request_dedup'").get().name,
      "request_dedup"
    );
    assert.equal(
      db.prepare("SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'training_samples'").get().name,
      "training_samples"
    );
    assert.equal(
      db.prepare("SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'training_releases'").get().name,
      "training_releases"
    );
    db.close();
  } finally {
    rmSync(dir, { recursive: true, force: true, maxRetries: 20, retryDelay: 100 });
  }
});

test("custom .skills naming is parsed", () => {
  const skill = customSkillFromMarkdown(
    "编写悬疑类型.skills",
    "# 悬疑编剧\n\n强调案件推进、线索公平和反转兑现。"
  );
  assert.equal(skill.name, "编写悬疑类型");
  assert.equal(skill.kind, "knowledge");
  assert.ok(skill.triggers.includes("悬疑"));
  assert.match(skill.prompt, /案件推进/);
});
