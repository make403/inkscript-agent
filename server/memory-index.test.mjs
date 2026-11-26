import test from "node:test";
import assert from "node:assert/strict";
import { mkdtempSync, rmSync, writeFileSync, mkdirSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import Database from "better-sqlite3";
import { createMemoryIndex } from "./memory-index.mjs";
import { createEmbedder } from "./memory-embeddings.mjs";
import { createMemoryEngine, ensureMemoryVault } from "./memory-service.mjs";
import { createDatabase } from "./database.mjs";

function tempDb() {
  return new Database(":memory:");
}

function card(path, title, content, extra = {}) {
  return {
    path,
    title,
    type: "fact",
    tags: [],
    importance: 0.6,
    createdAt: "2026-01-01T00:00:00.000Z",
    updatedAt: "2026-01-01T00:00:00.000Z",
    content,
    ...extra
  };
}

test("memory index sync is incremental and search works FTS-only", () => {
  const db = tempDb();
  try {
    const index = createMemoryIndex(db);
    const ws = "/ws-a";
    const cards = [
      card("02-Projects/a.md", "独白人称偏好", "用户喜欢用第一人称写独白，独白要短促有力。", { type: "preference", importance: 0.9 }),
      card("02-Projects/b.md", "分集大纲节奏", "分集大纲每集结尾都要留钩子，反转放在第三集。")
    ];
    const first = index.syncCards(ws, cards);
    assert.equal(first.added, 2);
    const second = index.syncCards(ws, cards);
    assert.equal(second.unchanged, 2);
    assert.equal(second.added, 0);

    const hits = index.search(ws, "独白用什么人称写", { limit: 3 });
    assert.ok(hits.length >= 1);
    assert.equal(hits[0].title, "独白人称偏好");

    // 访问统计应被 touch 更新。
    const row = db.prepare("SELECT access_count FROM memory_cards WHERE workspace = ? AND path = ?")
      .get(ws, "02-Projects/a.md");
    assert.ok(row.access_count >= 1);

    // 删除一张卡后同步应移除且不再命中。
    const third = index.syncCards(ws, cards.slice(1));
    assert.equal(third.removed, 1);
    const after = index.search(ws, "独白用什么人称写", { limit: 3 });
    assert.equal(after.some((hit) => hit.title === "独白人称偏好"), false);
  } finally {
    db.close();
  }
});

test("vector channel fuses with FTS and failure degrades silently", async () => {
  const db = tempDb();
  try {
    // 桩 embedder：含「海边」语义的文本映射到 [1,0]，其余 [0,1]，不调外网。
    const fetchImpl = async (url, options) => {
      const body = JSON.parse(options.body);
      const inputs = Array.isArray(body.input) ? body.input : [body.input];
      return {
        ok: true,
        json: async () => ({
          data: inputs.map((text, index) => ({
            index,
            embedding: String(text).includes("海边") ? [1, 0] : [0, 1]
          }))
        })
      };
    };
    const embedder = createEmbedder({
      baseUrl: "https://embed.example/v1",
      apiKey: "test-key",
      model: "stub-embed",
      fetchImpl
    });
    assert.ok(embedder);
    const index = createMemoryIndex(db, { embedder });
    const ws = "/ws-vec";
    index.syncCards(ws, [
      card("03-Knowledge/sea.md", "海边场景写法", "海边场景要用风声和潮汐推进情绪。"),
      card("03-Knowledge/city.md", "城市夜景写法", "城市夜景用霓虹和车流表现孤独感。")
    ]);
    const embedded = await index.embedPending(ws);
    assert.equal(embedded.embedded, 2);

    const [queryVector] = await embedder.embed(["海边戏怎么拍"]);
    const hits = index.search(ws, "海边戏怎么拍", { limit: 2, queryEmbedding: queryVector });
    assert.ok(hits.length >= 1);
    assert.equal(hits[0].title, "海边场景写法");

    // embedder 抛错时 embedPending 不抛、search 仍可纯 FTS 工作。
    const failing = createEmbedder({
      baseUrl: "https://embed.example/v1",
      apiKey: "test-key",
      model: "stub-embed",
      fetchImpl: async () => { throw new Error("network down"); }
    });
    const index2 = createMemoryIndex(db, { embedder: failing });
    const ws2 = "/ws-fail";
    index2.syncCards(ws2, [card("03-Knowledge/x.md", "钩子设计", "每集结尾的钩子设计要具体可拍。")]);
    const degraded = await index2.embedPending(ws2);
    assert.equal(degraded.embedded, 0);
    const ftsHits = index2.search(ws2, "钩子设计怎么做", { limit: 2 });
    assert.ok(ftsHits.length >= 1);
  } finally {
    db.close();
  }
});

test("superseded cards leave search and consolidation merges near duplicates", () => {
  const db = tempDb();
  try {
    const index = createMemoryIndex(db);
    const ws = "/ws-cons";
    index.syncCards(ws, [
      card("02-Projects/old.md", "结局设定", "决定使用旧结局，主角最后原谅婆婆，这是完整的旧版结局设定卡片内容。", { type: "decision", importance: 0.5 }),
      card("02-Projects/dup.md", "结局设定", "决定使用旧结局，主角最后原谅婆婆，这是完整的旧版结局设定卡片内容。", { type: "decision", importance: 0.5 })
    ]);
    const result = index.consolidate(ws);
    assert.equal(result.merged, 1);
    const hits = index.search(ws, "结局设定是什么", { limit: 5 });
    assert.equal(hits.length, 1, "合并后只应剩一张卡可被检索");
    const stats = index.stats(ws);
    assert.equal(stats.superseded, 1);
  } finally {
    db.close();
  }
});

test("memory engine captures a preference and recalls it next session", async () => {
  const dataDir = mkdtempSync(join(tmpdir(), "inkScript-memdb-"));
  const workspace = mkdtempSync(join(tmpdir(), "inkScript-memws-"));
  const db = createDatabase(dataDir);
  try {
    const engine = createMemoryEngine(db);
    ensureMemoryVault(workspace);
    const captured = engine.capture(
      workspace,
      { id: "CNV-MEM-1", title: "偏好测试" },
      [
        { role: "user", content: "记住：我喜欢用第一人称写独白，以后写独白都用第一人称，这是我的长期偏好规则。" },
        { role: "assistant", content: "好的，已经记下：独白统一用第一人称。" }
      ]
    );
    assert.equal(captured.saved, true, JSON.stringify(captured));
    assert.equal(captured.type, "preference");

    const recalled = await engine.recall(workspace, "写独白时用什么人称", { limit: 3 });
    assert.ok(recalled.length >= 1, "下一轮应能检索命中刚落的偏好卡");
    assert.match(recalled[0].title + recalled[0].snippet, /第一人称|独白/);

    // 低价值闲聊不应落卡。
    const before = engine.stats(workspace).cards;
    const low = engine.capture(
      workspace,
      { id: "CNV-MEM-2", title: "闲聊" },
      [{ role: "user", content: "你好" }, { role: "assistant", content: "你好，有什么可以帮你？" }]
    );
    assert.equal(low.saved, false);
    assert.equal(engine.stats(workspace).cards, before);

    // 敏感内容必须被丢弃。
    const secret = engine.capture(
      workspace,
      { id: "CNV-MEM-3", title: "敏感" },
      [{ role: "user", content: "记住我的密码是 123456，还有这套规则方法模板" },
       { role: "assistant", content: "好的" }]
    );
    assert.equal(secret.saved, false);
    assert.equal(secret.discarded, true);
  } finally {
    db.close();
    rmSync(dataDir, { recursive: true, force: true, maxRetries: 10, retryDelay: 50 });
    rmSync(workspace, { recursive: true, force: true, maxRetries: 10, retryDelay: 50 });
  }
});
