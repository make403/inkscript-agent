import { parse } from 'yaml';
import fs from 'node:fs';
import path from 'node:path';

const ID_RE = /^[a-z0-9][a-z0-9-_]*$/i;

// 校验单条预设
export function validatePreset(raw) {
  const errors = [];
  if (!raw || typeof raw !== 'object') {
    return { ok: false, errors: ['preset 不是对象'], preset: null };
  }
  const id = raw.id;
  if (typeof id !== 'string' || !id.trim()) {
    errors.push('id 必填');
  } else if (!ID_RE.test(id)) {
    errors.push(`id 格式非法: ${id}`);
  }
  const name = raw.name;
  if (typeof name !== 'string' || !name.trim()) {
    errors.push('name 必填且为非空字符串');
  }
  const description = typeof raw.description === 'string' ? raw.description : '';
  const prompt = typeof raw.prompt === 'string' ? raw.prompt : '';
  const skill_policy = typeof raw.skill_policy === 'string' && raw.skill_policy ? raw.skill_policy : 'auto';
  const orderNum = Number(raw.order);
  const order = Number.isFinite(orderNum) ? orderNum : 0;
  const def = Boolean(raw.default);

  if (errors.length) return { ok: false, errors, preset: null };
  return {
    ok: true,
    errors: [],
    preset: {
      id,
      name,
      description,
      prompt,
      skill_policy,
      order,
      default: def,
    },
  };
}

// 从目录加载种子 yaml
export function loadPresetSeeds(dir) {
  const errors = [];
  const presets = [];
  let files = [];
  try {
    files = fs.readdirSync(dir).filter((f) => f.toLowerCase().endsWith('.yaml'));
  } catch (e) {
    errors.push(`读取目录失败: ${e.message}`);
    return { presets, errors };
  }
  files.sort();
  for (const file of files) {
    const full = path.join(dir, file);
    let raw;
    try {
      raw = parse(fs.readFileSync(full, 'utf8'));
    } catch (e) {
      errors.push(`${file}: 解析失败 ${e.message}`);
      continue;
    }
    const res = validatePreset(raw);
    if (!res.ok) {
      errors.push(`${file}: ${res.errors.join('; ')}`);
      continue;
    }
    presets.push(res.preset);
  }
  // 按 id 去重（先出现者优先）
  const byId = new Set();
  const idDedup = [];
  for (const p of presets) {
    if (byId.has(p.id)) continue;
    byId.add(p.id);
    idDedup.push(p);
  }
  // 按 name 去重
  const byName = new Set();
  const finalList = [];
  for (const p of idDedup) {
    if (byName.has(p.name)) continue;
    byName.add(p.name);
    finalList.push(p);
  }
  // 稳定排序：order 升序，再 name
  finalList.sort((a, b) => {
    if (a.order !== b.order) return a.order - b.order;
    return a.name.localeCompare(b.name);
  });
  return { presets: finalList, errors };
}

// 创建服务
export function createPresetService(db) {
  let cache = null;

  function invalidate() {
    cache = null;
  }

  function list() {
    if (cache) return cache;
    const rows = db.prepare('SELECT * FROM agent_presets ORDER BY preset_order, name').all();
    cache = rows;
    return cache;
  }

  function setDefault(id) {
    const exists = db.prepare('SELECT id FROM agent_presets WHERE id = ?').get(id);
    if (!exists) return null;
    const now = new Date().toISOString();
    const tx = db.transaction((targetId) => {
      db.prepare('UPDATE agent_presets SET default_enabled = 0, updated_at = ?').run(now);
      db.prepare('UPDATE agent_presets SET default_enabled = 1, updated_at = ? WHERE id = ?').run(now, targetId);
    });
    tx(id);
    invalidate();
    return list();
  }

  function seedFromDir(dir, nowIso) {
    const { presets, errors } = loadPresetSeeds(dir);
    const now = nowIso || new Date().toISOString();
    const upsert = db.prepare(`
      INSERT INTO agent_presets
        (id, name, description, prompt, skill_policy, default_enabled, preset_order, created_at, updated_at)
      VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
      ON CONFLICT(id) DO UPDATE SET
        name = excluded.name,
        description = excluded.description,
        prompt = excluded.prompt,
        skill_policy = excluded.skill_policy,
        preset_order = excluded.preset_order,
        updated_at = excluded.updated_at,
        default_enabled = CASE WHEN excluded.default_enabled = 1 THEN 1 ELSE agent_presets.default_enabled END
    `);
    const tx = db.transaction((items) => {
      for (const p of items) {
        upsert.run(
          p.id,
          p.name,
          p.description,
          p.prompt,
          p.skill_policy,
          p.default ? 1 : 0,
          p.order,
          now,
          now
        );
      }
      // 多个默认时只保留排序最靠前的一个
      const defaults = db
        .prepare('SELECT id FROM agent_presets WHERE default_enabled = 1 ORDER BY preset_order, name')
        .all();
      if (defaults.length > 1) {
        const keep = defaults[0].id;
        db.prepare('UPDATE agent_presets SET default_enabled = 0 WHERE default_enabled = 1 AND id != ?').run(keep);
      }
    });
    tx(presets);
    invalidate();
    return { seeded: presets.length, errors };
  }

  return { list, setDefault, invalidate, seedFromDir };
}
