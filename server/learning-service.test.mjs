import test from "node:test";
import assert from "node:assert/strict";
import { mkdtempSync, readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { createDatabase } from "./database.mjs";
import { analyzePlatformItems } from "./learning-service.mjs";
import { searchKnowledge } from "./knowledge-service.mjs";

test("platform hit analysis becomes long-term knowledge", async () => {
  const root = mkdtempSync(join(tmpdir(), "inkScript-learning-"));
  const db = createDatabase(root);
  try {
    const result = await analyzePlatformItems(root, db, {
      platform: "抖音",
      items: [
        {
          title: "前夫后悔了，她闪婚豪门后不原谅",
          summary: "离婚后女主隐藏身份，逆袭打脸并完成复仇。",
          metrics: { heat: 98000000, rank: 1 },
          fullText: "第1集\n1-1 宴会 日 内\n林晚：我回来了。\n顾沉：原来真相是这样。\n林晚：我不会原谅你。"
        },
        {
          title: "萌宝读心后全家追着我宠",
          summary: "萌宝读心，家庭团宠，连续反转。",
          metrics: { heat: 76000000, rank: 2 }
        }
      ]
    });
    assert.equal(result.imported.length, 2);
    const converted = readFileSync(result.imported[0].convertedPath, "utf8");
    assert.match(converted, /剧本结构理解/);
    assert.match(converted, /林晚/);
    const hits = searchKnowledge(root, "后悔 复仇");
    assert.ok(hits.some((hit) => hit.title.includes("前夫后悔")));
  } finally {
    db.close();
    rmSync(root, { recursive: true, force: true, maxRetries: 10, retryDelay: 50 });
  }
});
