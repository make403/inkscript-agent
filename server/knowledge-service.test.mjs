import test from "node:test";
import assert from "node:assert/strict";
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { createDatabase } from "./database.mjs";
import {
  createKnowledgeFolder,
  ensureKnowledgeRoot,
  importKnowledgeFiles,
  listKnowledgeTree,
  searchKnowledge
} from "./knowledge-service.mjs";

test("knowledge folders, conversion and search", async () => {
  const root = mkdtempSync(join(tmpdir(), "inkScript-knowledge-"));
  const db = createDatabase(root);
  try {
    const folder = createKnowledgeFolder(root, "知识", "待分类剧本");
    assert.equal(folder, "知识/待分类剧本");

    const csvPath = join(root, "test.csv");
    writeFileSync(csvPath, "类型,示例\n家庭伦理,婆媳冲突\n", "utf8");
    const results = await importKnowledgeFiles(root, db, {
      paths: [csvPath],
      targetPath: folder,
      rightsStatus: "owned",
      allowedUse: "full"
    });
    assert.equal(results[0].status, "converted");

    const tree = listKnowledgeTree(root);
    assert.deepEqual(tree.map((item) => item.name), ["内容", "知识", "项目", "提示词", "归档"]);
    const target = tree.find((item) => item.path === "知识")
      ?.children.find((item) => item.path === folder);
    const asset = target.children.find((item) => item.type === "folder");
    assert.ok(asset.children.some((item) => item.name === "converted.md"));

    const hits = searchKnowledge(root, "家庭伦理 婆媳");
    assert.equal(hits.length, 1);
    assert.equal(hits[0].title, "test");
  } finally {
    db.close();
    rmSync(root, { recursive: true, force: true, maxRetries: 10, retryDelay: 50 });
  }
});

test("legacy knowledge directories move into archive", () => {
  const root = mkdtempSync(join(tmpdir(), "inkScript-knowledge-migration-"));
  try {
    mkdirSync(join(root, "knowledge", "99_平台爆款分析"), { recursive: true });
    writeFileSync(
      join(root, "knowledge", "99_平台爆款分析", "legacy.md"),
      "# legacy",
      "utf8"
    );

    ensureKnowledgeRoot(root);
    const tree = listKnowledgeTree(root);
    assert.equal(tree.some((item) => item.name === "99_平台爆款分析"), false);
    const archive = tree.find((item) => item.name === "归档");
    const legacy = archive.children.find((item) => item.name === "旧分类");
    assert.ok(legacy.children.some((item) => item.name === "99_平台爆款分析"));
  } finally {
    rmSync(root, { recursive: true, force: true, maxRetries: 10, retryDelay: 50 });
  }
});
