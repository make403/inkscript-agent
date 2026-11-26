import test from "node:test";
import assert from "node:assert/strict";
import { mkdtempSync, rmSync} from "node:fs";
import { tmpdir} from "node:os";
import { join} from "node:path";
import {
NEWS_LIMITS,
SeenStore,
dedupeNewsItems,
jaccardSimilarity,
normalizeTitle,
normalizeUrl,
runPool,
titleKey
} from "../electron/news-utils.mjs";

test("normalizeTitle strips source suffixes and bracket tags", () => {
assert.equal(normalizeTitle("短剧《归来》爆火出圈 - 红果短剧"), "短剧《归来》爆火出圈");
assert.equal(normalizeTitle("爆款短剧拆解 | 数据眼"), "爆款短剧拆解");
assert.equal(titleKey("短剧 归来！ - 某平台"), titleKey("短剧归来"));
});

test("normalizeUrl removes tracking params and trailing slash", () => {
assert.equal(
normalizeUrl("HTTPS://Example.com/a/b/?utm_source=x&id=3#frag"),
"https://example.com/a/b?id=3"
);
assert.equal(normalizeUrl("https://a.com/x/?spm=1&from=share"), "https://a.com/x");
});

test("dedupeNewsItems merges same story from different sources, keeps higher score", () => {
const items = [
{ title: "爆款短剧《归来》登顶热榜", url: "https://a.com/n/1?utm_source=x", score: 6},
{ title: "爆款短剧《归来》登顶热榜！", url: "https://b.com/news/9", score: 9},
{ title: "另一条完全不同的资讯标题内容", url: "https://c.com/n/2", score: 5}
];
const out = dedupeNewsItems(items);
assert.equal(out.length, 2);
assert.equal(out[0].score, 9);
assert.ok(jaccardSimilarity(titleKey(items[0].title), titleKey(items[1].title)) >= 0.82);
});

test("runPool preserves order and tolerates worker errors", async () => {
const out = await runPool([1, 2, 3, 4], 2, async (n) => {
if (n === 3) throw new Error("boom");
return n * 10;
});
assert.deepEqual(out, [10, 20, null, 40]);
});

test("SeenStore filters seen items within ttl and force bypasses", () => {
const dir = mkdtempSync(join(tmpdir(), "ink-seen-"));
try {
const file = join(dir, "seen.json");
let now = 1_000_000_000_000;
const store = new SeenStore(file, { ttlDays: 7, now: () => now}).load();
const items = [{ title: "短剧甲登顶榜单"}, { title: "短剧乙首发预告"}];
assert.equal(store.filterUnseen(items).length, 2);
store.mark([items[0]]);
assert.deepEqual(store.filterUnseen(items).map((i) => i.title), ["短剧乙首发预告"]);
assert.equal(store.filterUnseen(items, { force: true}).length, 2);
// 8 天后过期，可再次出现
now += 8 * 24 * 3600 * 1000;
assert.equal(store.filterUnseen(items).length, 2);
// 重新落盘后仍能读回
store.mark(items);
const reloaded = new SeenStore(file, { ttlDays: 7, now: () => now}).load();
assert.equal(reloaded.isSeen(items[0]), true);
} finally {
rmSync(dir, { recursive: true, force: true});
}
});

test("NEWS_LIMITS reflects the raised caps", () => {
assert.equal(NEWS_LIMITS.perPlatform, 20);
assert.equal(NEWS_LIMITS.candidatePool, 60);
assert.equal(NEWS_LIMITS.hot, 30);
assert.equal(NEWS_LIMITS.insights, 30);
});
