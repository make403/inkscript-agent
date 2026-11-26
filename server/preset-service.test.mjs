import test from "node:test";
import assert from "node:assert/strict";
import Database from "better-sqlite3";
import { mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import {
  createPresetService,
  loadPresetSeeds,
  validatePreset
} from "./preset-service.mjs";

function makeDb() {
  const db = new Database(":memory:");
  db.exec(`
    CREATE TABLE agent_presets (
      id TEXT PRIMARY KEY, name TEXT, description TEXT, prompt TEXT,
      skill_policy TEXT, default_enabled INTEGER, preset_order INTEGER,
      created_at TEXT, updated_at TEXT
    );
  `);
  return db;
}

test("validatePreset rejects missing id/name and normalizes defaults", () => {
  assert.equal(validatePreset({ name: "x" }).ok, false);
  assert.equal(validatePreset({ id: "a b", name: "x" }).ok, false);
  const ok = validatePreset({ id: "mode-a", name: "模式A" });
  assert.equal(ok.ok, true);
  assert.equal(ok.preset.skill_policy, "auto");
  assert.equal(ok.preset.order, 0);
});

test("loadPresetSeeds dedupes by id/name and sorts stably", () => {
  const dir = mkdtempSync(join(tmpdir(), "ink-presets-"));
  try {
    writeFileSync(join(dir, "b.yaml"), "id: mode-b\nname: 乙模式\norder: 2\n");
    writeFileSync(join(dir, "a.yaml"), "id: mode-a\nname: 甲模式\norder: 1\n");
    writeFileSync(join(dir, "dup.yaml"), "id: mode-a\nname: 甲模式二号\norder: 9\n");
    writeFileSync(join(dir, "bad.yaml"), "name: 缺id\n");
    const { presets, errors } = loadPresetSeeds(dir);
    assert.deepEqual(presets.map((p) => p.id), ["mode-a", "mode-b"]);
    assert.equal(errors.length, 1);
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
});

test("setDefault keeps exactly one default and list caches until invalidated", () => {
  const db = makeDb();
  try {
    const service = createPresetService(db);
    const dir = mkdtempSync(join(tmpdir(), "ink-presets2-"));
    try {
      writeFileSync(join(dir, "a.yaml"), "id: mode-a\nname: 甲模式\norder: 1\ndefault: true\n");
      writeFileSync(join(dir, "b.yaml"), "id: mode-b\nname: 乙模式\norder: 2\ndefault: true\n");
      const seeded = service.seedFromDir(dir, new Date().toISOString());
      assert.equal(seeded.seeded, 2);
    } finally {
      rmSync(dir, { recursive: true, force: true });
    }
    // 两个种子都标 default 时，服务层修正为恰好一个（排序最靠前）
    let defaults = service.list().filter((p) => p.default_enabled === 1);
    assert.equal(defaults.length, 1);
    assert.equal(defaults[0].id, "mode-a");
    const result = service.setDefault("mode-b");
    defaults = result.filter((p) => p.default_enabled === 1);
    assert.equal(defaults.length, 1);
    assert.equal(defaults[0].id, "mode-b");
    assert.equal(service.setDefault("missing"), null);
  } finally {
    db.close();
  }
});
