import test from "node:test";
import assert from "node:assert/strict";
import Database from "better-sqlite3";
import { mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import {
  isDuplicateSkill,
  parseSkillMetadata,
  skillContentHash
} from "./skill-metadata.mjs";
import { createSkillRegistry, skillsDirSignature } from "./skill-registry.mjs";

test("parseSkillMetadata prefers frontmatter, falls back to file base name", () => {
  const withFm = parseSkillMetadata({
    fileName: "whatever.skills",
    content: "---\nname: 悬疑编剧\ndescription: 写悬疑\n---\n\n正文内容"
  });
  assert.equal(withFm.name, "悬疑编剧");
  assert.equal(withFm.description, "写悬疑");
  assert.match(withFm.prompt, /正文内容/);

  const fallback = parseSkillMetadata({ fileName: "都市编剧.skills", content: "# 都市\n\n正文" });
  assert.equal(fallback.name, "都市编剧");
  assert.ok(fallback.triggers.includes("都市编剧"));
});

test("legacy custom file keeps alias trigger without touching display name", () => {
  const skill = parseSkillMetadata({
    fileName: "编写悬疑类型.skills",
    content: "# 悬疑编剧\n\n强调案件推进。"
  });
  assert.equal(skill.name, "编写悬疑类型");
  assert.ok(skill.triggers.includes("悬疑"));
});

test("isDuplicateSkill matches by normalized name or content hash", () => {
  const existing = [{ name: "悬疑 编剧", contentHash: skillContentHash("abc") }];
  assert.equal(isDuplicateSkill({ name: "悬疑编剧", content: "zzz" }, existing).duplicate, true);
  assert.equal(isDuplicateSkill({ name: "新技能", content: "abc" }, existing).duplicate, true);
  assert.equal(isDuplicateSkill({ name: "新技能", content: "xyz" }, existing).duplicate, false);
});

test("skill registry caches until dir signature changes or invalidated", () => {
  const db = new Database(":memory:");
  const dir = mkdtempSync(join(tmpdir(), "ink-skills-"));
  try {
    db.exec(`CREATE TABLE skills (id TEXT PRIMARY KEY, name TEXT, manifest_json TEXT);`);
    db.prepare("INSERT INTO skills (id, name, manifest_json) VALUES ('a', '甲', '{}')").run();
    const registry = createSkillRegistry(db, dir);
    assert.equal(registry.list().length, 1);
    db.prepare("INSERT INTO skills (id, name, manifest_json) VALUES ('b', '乙', '{}')").run();
    // 签名未变时走缓存（仍为 1 条），invalidate 后读到 2 条
    assert.equal(registry.list().length, 1);
    registry.invalidate();
    assert.equal(registry.list().length, 2);
    const before = skillsDirSignature(dir);
    writeFileSync(join(dir, "new.skills"), "x");
    assert.notEqual(skillsDirSignature(dir), before);
  } finally {
    db.close();
    rmSync(dir, { recursive: true, force: true });
  }
});
