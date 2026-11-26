import test from "node:test";
import assert from "node:assert/strict";
import {
  chunkText,
  classifyMemoryType,
  contentHash,
  decayWeight,
  extractCardMeta,
  finalRankScore,
  judgeDuplicate,
  normalizeTitleKey,
  rrfFuse,
  scoreCandidateMemory,
  textSimilarity
} from "./memory-core.mjs";

test("memory scoring routes save/queue/discard and blocks secrets", () => {
  const rich = scoreCandidateMemory(
    "决定：这个项目以后都用后悔流结构，每集结尾必须有钩子，下一步先完成前三集大纲，包含完整的人物设定和反转规则模板。",
    { type: "decision" }
  );
  assert.ok(rich.total >= 6, `expected save-level score, got ${rich.total}`);
  assert.equal(rich.route, "save");
  assert.ok(rich.importance > rich.total / 10, "decision type should boost importance");

  const low = scoreCandidateMemory("你好");
  assert.equal(low.route, "discard");

  const secret = scoreCandidateMemory("记住我的密码是 123456，这是一条长期规则和方法模板");
  assert.equal(secret.sensitive, true);
  assert.equal(secret.route, "discard");
});

test("memory type classification prioritises preference over decision over fact", () => {
  assert.equal(classifyMemoryType("我喜欢用第一人称写独白，以后都这样"), "preference");
  assert.equal(classifyMemoryType("决定了，结局改为不原谅"), "decision");
  assert.equal(classifyMemoryType("短剧行业今年增长很快"), "fact");
});

test("duplicate judgement covers exact, near, supersede and none", () => {
  const existing = [{
    id: "card-1",
    contentHash: contentHash("完全相同的内容"),
    titleKey: normalizeTitleKey("结局设定"),
    text: "决定使用旧结局，主角最后原谅了婆婆。",
    type: "decision"
  }];
  assert.deepEqual(
    judgeDuplicate({ hash: contentHash("完全相同的内容"), titleKey: "别的", text: "无关" }, existing),
    { kind: "exact", targetId: "card-1" }
  );
  const near = judgeDuplicate(
    { hash: "x", titleKey: normalizeTitleKey("结局设定"), text: "补充说明" },
    existing
  );
  assert.equal(near.kind, "near");
  assert.equal(near.targetId, "card-1");
  const supersede = judgeDuplicate(
    { hash: "x", titleKey: normalizeTitleKey("结局设定"), text: "决定推翻之前的方案，不再使用旧结局" },
    existing
  );
  assert.equal(supersede.kind, "supersede");
  const none = judgeDuplicate(
    { hash: "x", titleKey: normalizeTitleKey("天气记录"), text: "今天下雨了" },
    existing
  );
  assert.equal(none.kind, "none");
  assert.equal(none.targetId, null);
});

test("rrf fusion rewards items ranked by both channels", () => {
  const fused = rrfFuse([
    [{ id: "a" }, { id: "b" }, { id: "c" }],
    [{ id: "b" }, { id: "a" }, { id: "d" }]
  ]);
  // b 与 a 都被两路命中，分数应高于只被一路命中的 c/d。
  assert.ok(fused.get("b") > fused.get("c"));
  assert.ok(fused.get("a") > fused.get("d"));
  assert.equal(finalRankScore(0, 0, 1), 0);
  assert.ok(finalRankScore(fused.get("b"), Math.max(...fused.values()), 1) <= 1);
});

test("decay weight prefers fresh and frequently accessed cards", () => {
  const now = Date.now();
  const fresh = decayWeight({
    importance: 0.8,
    updatedAt: new Date(now).toISOString(),
    accessCount: 12,
    now
  });
  const stale = decayWeight({
    importance: 0.8,
    updatedAt: new Date(now - 180 * 24 * 60 * 60 * 1000).toISOString(),
    accessCount: 0,
    now
  });
  assert.ok(fresh > stale * 1.5, `fresh ${fresh} should clearly beat stale ${stale}`);
  const lowImportance = decayWeight({
    importance: 0.1,
    updatedAt: new Date(now).toISOString(),
    accessCount: 0,
    now
  });
  assert.ok(fresh > lowImportance);
});

test("chunking and card meta extraction", () => {
  const chunks = chunkText("甲".repeat(1500));
  assert.ok(chunks.length >= 3);
  assert.equal(chunkText("").length, 0);
  assert.ok(textSimilarity("短剧剧本结构与钩子设计", "短剧剧本结构与钩子设计") === 1);
  assert.ok(textSimilarity("短剧剧本结构与钩子设计", "今天天气晴朗适合出门") < 0.2);
  const meta = extractCardMeta(
    "# 标题卡\n\n正文\n\n## 元数据\n\n- Type: preference\n- Tags: 独白, 人称\n- Updated: 2026-01-02T00:00:00.000Z\n",
    "fallback"
  );
  assert.equal(meta.title, "标题卡");
  assert.equal(meta.type, "preference");
  assert.deepEqual(meta.tags, ["独白", "人称"]);
});
