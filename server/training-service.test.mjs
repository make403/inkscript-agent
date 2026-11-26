import test from "node:test";
import assert from "node:assert/strict";
import { existsSync, mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { createDatabase } from "./database.mjs";
import {
  createTrainingSampleFromProject,
  getActiveTrainingContext,
  publishTrainingRelease,
  reviewTrainingSample
} from "./training-service.mjs";

test("central training samples require review before release and prompt injection", () => {
  const root = mkdtempSync(join(tmpdir(), "inkScript-training-"));
  const db = createDatabase(root);
  try {
    const sample = createTrainingSampleFromProject(db, root, {
      skillId: "script-generation-rules",
      clientId: "CLI-A",
      sourceProjectId: "PRJ-TRAIN-001",
      sourceConversationId: "CNV-TRAIN-001",
      title: "训练回归样本",
      beforeText: "写一个家庭逆袭短剧。",
      afterText: "选型、人物、冲突、大纲、场次、连续性、剧本、钩子、反转、红线均已检查。",
      reasoning: "先用身份差建立冲突，再用规则和事实兑现反转。",
      qualityScore: 91,
      tags: ["家庭伦理", "测试"]
    });
    assert.equal(sample.status, "staging");
    assert.equal(getActiveTrainingContext(root, "script-generation-rules"), null);

    reviewTrainingSample(db, root, sample.id, {
      decision: "approved",
      reviewer: "主编",
      reviewNote: "符合当前 Skill 边界"
    });
    const release = publishTrainingRelease(db, root, {
      skillId: "script-generation-rules",
      changelog: "新增 1 个审核通过样本"
    });
    assert.equal(release.release.version, "v1.0.0");
    assert.equal(release.release.benchmark_pass, 1);
    assert.ok(existsSync(join(root, "training", "script-generation-rules", "gold", "v1.0.0.jsonl")));

    const active = getActiveTrainingContext(root, "script-generation-rules");
    assert.equal(active.version, "v1.0.0");
    assert.equal(active.examples.length, 1);
    assert.match(active.examples[0].reasoning, /身份差/);
  } finally {
    db.close();
    rmSync(root, { recursive: true, force: true, maxRetries: 10, retryDelay: 50 });
  }
});

test("training release refuses samples that do not cover the regression gate", () => {
  const root = mkdtempSync(join(tmpdir(), "inkScript-training-gate-"));
  const db = createDatabase(root);
  try {
    const sample = createTrainingSampleFromProject(db, root, {
      skillId: "script-generation-rules",
      title: "不完整样本",
      beforeText: "生成剧本",
      afterText: "只有一个大纲。"
    });
    reviewTrainingSample(db, root, sample.id, { decision: "approved" });
    assert.throws(
      () => publishTrainingRelease(db, root, { skillId: "script-generation-rules" }),
      /回归测试未通过/
    );
  } finally {
    db.close();
    rmSync(root, { recursive: true, force: true, maxRetries: 10, retryDelay: 50 });
  }
});
