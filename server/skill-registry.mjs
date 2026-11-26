import { existsSync, readdirSync, statSync } from "node:fs";
import { join } from "node:path";

/*
 * 技能注册表缓存：列表数据仍以 SQLite 为准，但把「查表 + manifest 解析」
 * 的结果缓存下来；失效信号 = skills 目录签名（顶层条目数 + 最大 mtime）
 * 变化，或写操作后显式 invalidate()。
 */

export function skillsDirSignature(root) {
  if (!root || !existsSync(root)) return "missing";
  let count = 0;
  let maxMtime = 0;
  const walk = (dir, depth) => {
    let entries = [];
    try {
      entries = readdirSync(dir, { withFileTypes: true });
    } catch {
      return;
    }
    for (const entry of entries) {
      count += 1;
      try {
        const st = statSync(join(dir, entry.name));
        if (st.mtimeMs > maxMtime) maxMtime = st.mtimeMs;
      } catch { /* 单个条目 stat 失败不影响签名 */ }
      if (entry.isDirectory() && depth < 1) walk(join(dir, entry.name), depth + 1);
    }
  };
  walk(root, 0);
  return `${count}:${Math.round(maxMtime)}`;
}

export function createSkillRegistry(db, skillsRoot) {
  let cache = null;
  let cacheSignature = null;

  function load() {
    return db.prepare("SELECT * FROM skills ORDER BY name").all().map((skill) => {
      let manifest = {};
      try {
        manifest = JSON.parse(skill.manifest_json);
      } catch { /* 历史坏数据按空 manifest 处理 */ }
      return { ...skill, manifest };
    });
  }

  return {
    list() {
      const signature = skillsDirSignature(skillsRoot);
      if (cache && signature === cacheSignature) return cache;
      cache = load();
      cacheSignature = signature;
      return cache;
    },
    invalidate() {
      cache = null;
      cacheSignature = null;
    }
  };
}
