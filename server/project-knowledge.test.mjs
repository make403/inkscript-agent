import test from "node:test";
import assert from "node:assert/strict";
import { existsSync, mkdtempSync, readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { createDatabase } from "./database.mjs";
import { captureCompletedProject } from "./project-knowledge.mjs";

test("completed script creates a named project knowledge base", () => {
  const root = mkdtempSync(join(tmpdir(), "inkScript-project-knowledge-"));
  const db = createDatabase(root);
  const agentDir = join(root, ".inkScript");
  try {
    const conversation = {
      id: "CNV-PROJECT-001",
      title: "新对话",
      preset_id: "creation-mode"
    };
    const messages = [
      { role: "user", content: "暂用剧名：《测试逆袭剧本》。写一个家庭伦理逆袭短剧。" },
      {
        role: "assistant",
        content: [
          "质量评分：86",
          "",
          "## 项目自我学习",
          "",
          "- 有效钩子：婚礼当众揭穿身份。",
          "- 可复用规则：先压后扬，三集内完成第一次兑现。"
        ].join("\n")
      }
    ];
    const workflow = {
      version: 1,
      presetId: "creation-mode",
      stage: "complete",
      history: [{ from: "rewrite", to: "complete" }],
      updatedAt: new Date().toISOString()
    };

    const result = captureCompletedProject(db, agentDir, {
      conversation,
      dataDir: root,
      messages,
      assistantContent: messages[1].content,
      workflow,
      mode: "国内创作模式(自动)",
      genre: "家庭伦理"
    });

    assert.equal(result.projectName, "测试逆袭剧本");
    assert.equal(result.knowledgePath, "项目/测试逆袭剧本");
    assert.equal(result.score, 86);
    assert.equal(result.trainingSample.status, "staging");
    assert.equal(result.trainingSample.skill_id, "script-generation-rules");

    const projectDir = join(agentDir, "knowledge", "项目", "测试逆袭剧本");
    assert.equal(existsSync(join(projectDir, "converted.md")), true);
    assert.equal(existsSync(join(projectDir, "meta.json")), true);
    assert.equal(existsSync(join(projectDir, "chunks.jsonl")), true);
    assert.match(readFileSync(join(projectDir, "converted.md"), "utf8"), /有效钩子/);

    const project = db.prepare("SELECT * FROM projects WHERE id = ?").get(result.projectId);
    assert.equal(project.title, "测试逆袭剧本");
    assert.equal(project.status, "completed");
    assert.equal(project.progress, 100);

    const knowledge = db.prepare("SELECT * FROM knowledge_sources WHERE path = ?").get("项目/测试逆袭剧本");
    assert.equal(knowledge.path, "项目/测试逆袭剧本");
    assert.equal(knowledge.allowed_use, "full");

    const firstSample = db.prepare("SELECT * FROM training_samples WHERE id = ?").get(result.trainingSample.id);
    assert.equal(firstSample.status, "staging");
    assert.equal(firstSample.skill_id, "script-generation-rules");
    assert.ok(existsSync(join(root, "training", "script-generation-rules", "staging", `${firstSample.id}.json`)));

    const secondResult = captureCompletedProject(db, agentDir, {
      conversation,
      dataDir: root,
      messages,
      assistantContent: messages[1].content,
      workflow,
      mode: "国内创作模式(自动)",
      genre: "家庭伦理"
    });
    assert.equal(secondResult.trainingSample.duplicate, true);
    assert.equal(db.prepare("SELECT COUNT(*) AS count FROM training_samples").get().count, 1);
  } finally {
    db.close();
    rmSync(root, { recursive: true, force: true, maxRetries: 10, retryDelay: 50 });
  }
});

test("incomplete workflow does not create project knowledge", () => {
  const root = mkdtempSync(join(tmpdir(), "inkScript-project-pending-"));
  const db = createDatabase(root);
  try {
    const result = captureCompletedProject(db, join(root, ".inkScript"), {
      conversation: { id: "CNV-PROJECT-002", title: "未完成项目", preset_id: "creation-mode" },
      messages: [{ role: "user", content: "继续" }],
      assistantContent: "当前仍在审核阶段。",
      workflow: { version: 1, presetId: "creation-mode", stage: "review", history: [] },
      mode: "国内创作模式(自动)",
      genre: "家庭伦理"
    });
    assert.equal(result, null);
  } finally {
    db.close();
    rmSync(root, { recursive: true, force: true, maxRetries: 10, retryDelay: 50 });
  }
});
