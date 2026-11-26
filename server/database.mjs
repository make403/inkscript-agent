import Database from "better-sqlite3";
import { createHash } from "node:crypto";
import { mkdirSync, existsSync, readFileSync, readdirSync, unlinkSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { parse as parseYaml } from "yaml";
import { createPresetService } from "./preset-service.mjs";
import { parseSkillMetadata } from "./skill-metadata.mjs";

const __dirname = dirname(fileURLToPath(import.meta.url));

/*
 * SQLite 负责保存会话、消息、预设、Skill 登记和培训样本。presets/skills 的源文件
 * 仍以磁盘为准，应用每次启动会同步到数据库，避免手工改 YAML 后还要写迁移。
 */
const appRoot = join(__dirname, "..");

const migrations = [
  {
    id: "001_initial",
    sql: `
      CREATE TABLE IF NOT EXISTS projects (
        id TEXT PRIMARY KEY,
        title TEXT NOT NULL,
        status TEXT NOT NULL,
        requirement TEXT NOT NULL,
        formula TEXT NOT NULL,
        progress INTEGER NOT NULL DEFAULT 0,
        score INTEGER,
        similarity REAL,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
      );

      CREATE TABLE IF NOT EXISTS jobs (
        id TEXT PRIMARY KEY,
        project_id TEXT,
        type TEXT NOT NULL,
        status TEXT NOT NULL,
        progress INTEGER NOT NULL DEFAULT 0,
        current_step TEXT,
        error TEXT,
        created_at TEXT NOT NULL,
        started_at TEXT,
        finished_at TEXT,
        FOREIGN KEY (project_id) REFERENCES projects(id)
      );

      CREATE TABLE IF NOT EXISTS job_steps (
        id TEXT PRIMARY KEY,
        job_id TEXT NOT NULL,
        step_index INTEGER NOT NULL,
        name TEXT NOT NULL,
        status TEXT NOT NULL,
        detail TEXT,
        started_at TEXT,
        finished_at TEXT,
        FOREIGN KEY (job_id) REFERENCES jobs(id)
      );

      CREATE TABLE IF NOT EXISTS knowledge_sources (
        id TEXT PRIMARY KEY,
        title TEXT NOT NULL,
        path TEXT NOT NULL,
        rights_status TEXT NOT NULL,
        allowed_use TEXT NOT NULL,
        status TEXT NOT NULL,
        metadata_json TEXT NOT NULL DEFAULT '{}',
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
      );

      CREATE TABLE IF NOT EXISTS skills (
        id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        version TEXT NOT NULL,
        kind TEXT NOT NULL,
        enabled INTEGER NOT NULL DEFAULT 0,
        scope TEXT NOT NULL,
        manifest_json TEXT NOT NULL DEFAULT '{}',
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
      );

      CREATE TABLE IF NOT EXISTS audit_logs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        actor TEXT NOT NULL,
        action TEXT NOT NULL,
        target_type TEXT,
        target_id TEXT,
        detail_json TEXT NOT NULL DEFAULT '{}',
        created_at TEXT NOT NULL
      );

      CREATE TABLE IF NOT EXISTS schema_migrations (
        id TEXT PRIMARY KEY,
        applied_at TEXT NOT NULL
      );
    `
  },
  {
    id: "002_conversational_agent",
    sql: `
      CREATE TABLE IF NOT EXISTS agent_presets (
        id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        description TEXT NOT NULL,
        prompt TEXT NOT NULL,
        skill_policy TEXT NOT NULL,
        default_enabled INTEGER NOT NULL DEFAULT 0,
        preset_order INTEGER NOT NULL DEFAULT 0,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
      );

      CREATE TABLE IF NOT EXISTS conversations (
        id TEXT PRIMARY KEY,
        title TEXT NOT NULL,
        preset_id TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'active',
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        FOREIGN KEY (preset_id) REFERENCES agent_presets(id)
      );

      CREATE TABLE IF NOT EXISTS messages (
        id TEXT PRIMARY KEY,
        conversation_id TEXT NOT NULL,
        role TEXT NOT NULL,
        content TEXT NOT NULL,
        skill_ids_json TEXT NOT NULL DEFAULT '[]',
        metadata_json TEXT NOT NULL DEFAULT '{}',
        created_at TEXT NOT NULL,
        FOREIGN KEY (conversation_id) REFERENCES conversations(id)
      );

      CREATE INDEX IF NOT EXISTS idx_messages_conversation
      ON messages(conversation_id, created_at);

      DELETE FROM skills;
    `
  },
  {
    id: "003_workspaces_and_archive",
    sql: `
      CREATE TABLE IF NOT EXISTS workspaces (
        id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        path TEXT NOT NULL,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        archived_at TEXT
      );

      ALTER TABLE conversations ADD COLUMN workspace_id TEXT;
      ALTER TABLE conversations ADD COLUMN archived_at TEXT;
    `
  },
  {
    id: "004_pinned_conversations",
    sql: `
      ALTER TABLE conversations ADD COLUMN pinned_at TEXT;
    `
  },
  {
    id: "005_conversation_checkpoints",
    sql: `
      CREATE TABLE IF NOT EXISTS conversation_checkpoints (
        id TEXT PRIMARY KEY,
        conversation_id TEXT NOT NULL,
        commit_hash TEXT NOT NULL,
        message TEXT NOT NULL,
        created_at TEXT NOT NULL,
        FOREIGN KEY (conversation_id) REFERENCES conversations(id)
      );

      CREATE INDEX IF NOT EXISTS idx_checkpoints_conversation
      ON conversation_checkpoints(conversation_id, created_at DESC);
    `
  },
  {
    id: "006_markdown_memory_mode",
    sql: `
      ALTER TABLE conversations ADD COLUMN knowledge_mode TEXT NOT NULL DEFAULT 'knowledge';
    `
  },
  {
    id: "007_creation_workflow_state",
    sql: `
      ALTER TABLE conversations ADD COLUMN workflow_json TEXT NOT NULL DEFAULT '{}';
    `
  },
  {
    id: "008_client_data_scope",
    sql: `
      ALTER TABLE conversations ADD COLUMN client_id TEXT NOT NULL DEFAULT 'host';
      ALTER TABLE audit_logs ADD COLUMN client_id TEXT NOT NULL DEFAULT 'host';

      CREATE INDEX IF NOT EXISTS idx_conversations_client
      ON conversations(client_id, updated_at DESC);

      CREATE INDEX IF NOT EXISTS idx_audit_client
      ON audit_logs(client_id, id DESC);
    `
  },
  {
    id: "009_request_dedup",
    sql: `
      CREATE TABLE IF NOT EXISTS request_dedup (
        id TEXT PRIMARY KEY,
        client_id TEXT NOT NULL,
        response_json TEXT,
        created_at TEXT NOT NULL
      );

      CREATE INDEX IF NOT EXISTS idx_request_dedup_created
      ON request_dedup(created_at DESC);
    `
  },
  {
    id: "010_central_training_pipeline",
    sql: `
      CREATE TABLE IF NOT EXISTS training_samples (
        id TEXT PRIMARY KEY,
        skill_id TEXT NOT NULL,
        client_id TEXT NOT NULL,
        source_type TEXT NOT NULL DEFAULT 'completed_project',
        source_project_id TEXT,
        source_conversation_id TEXT,
        sample_type TEXT NOT NULL DEFAULT 'positive',
        title TEXT NOT NULL,
        before_text TEXT NOT NULL DEFAULT '',
        after_text TEXT NOT NULL DEFAULT '',
        reasoning TEXT NOT NULL DEFAULT '',
        tags_json TEXT NOT NULL DEFAULT '[]',
        quality_score INTEGER,
        status TEXT NOT NULL DEFAULT 'staging',
        reviewer TEXT,
        review_note TEXT,
        release_version TEXT,
        fingerprint TEXT NOT NULL UNIQUE,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        reviewed_at TEXT
      );

      CREATE INDEX IF NOT EXISTS idx_training_samples_status
      ON training_samples(skill_id, status, created_at DESC);

      CREATE TABLE IF NOT EXISTS training_releases (
        id TEXT PRIMARY KEY,
        skill_id TEXT NOT NULL,
        version TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'published',
        sample_count INTEGER NOT NULL DEFAULT 0,
        benchmark_pass INTEGER NOT NULL DEFAULT 0,
        changelog TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL,
        published_at TEXT
      );

      CREATE UNIQUE INDEX IF NOT EXISTS idx_training_release_version
      ON training_releases(skill_id, version);

      CREATE TABLE IF NOT EXISTS training_benchmarks (
        id TEXT PRIMARY KEY,
        skill_id TEXT NOT NULL,
        title TEXT NOT NULL,
        input_text TEXT NOT NULL,
        expected_text TEXT NOT NULL DEFAULT '',
        required_terms_json TEXT NOT NULL DEFAULT '[]',
        created_at TEXT NOT NULL
      );
    `
  },
  {
    id: "011_conversation_clipboard",
    sql: `
      CREATE TABLE IF NOT EXISTS conversation_clipboard (
        id INTEGER PRIMARY KEY CHECK (id = 1),
        payload_json TEXT NOT NULL,
        copied_by TEXT NOT NULL,
        copied_at TEXT NOT NULL
      );
    `
  }
];

function now() {
  return new Date().toISOString();
}

export function createDatabase(dataDir) {
  mkdirSync(dataDir, { recursive: true });
  const db = new Database(join(dataDir, "inkScript.sqlite"));
  db.pragma("journal_mode = WAL");
  db.pragma("foreign_keys = ON");
  db.pragma("busy_timeout = 10000");
  db.pragma("synchronous = NORMAL");
  db.exec(`
    CREATE TABLE IF NOT EXISTS schema_migrations (
      id TEXT PRIMARY KEY,
      applied_at TEXT NOT NULL
    );
  `);

  for (const migration of migrations) {
    const existing = db.prepare("SELECT id FROM schema_migrations WHERE id = ?").get(migration.id);
    if (existing) continue;
    const transaction = db.transaction(() => {
      db.exec(migration.sql);
      db.prepare("INSERT INTO schema_migrations (id, applied_at) VALUES (?, ?)").run(migration.id, now());
    });
    transaction();
  }

  db.prepare("DELETE FROM request_dedup WHERE created_at < ?").run(
    new Date(Date.now() - 30 * 24 * 60 * 60 * 1000).toISOString()
  );
  seed(db);
  syncDefinitionFiles(db, dataDir);
  backupDatabase(db, dataDir);
  return db;
}

function backupDatabase(db, dataDir) {
  try {
    const backupDir = join(dataDir, "backups");
    mkdirSync(backupDir, { recursive: true });
    const date = new Date().toISOString().slice(0, 10);
    const target = join(backupDir, `inkScript-${date}.sqlite`);
    if (!existsSync(target)) {
      db.exec(`VACUUM INTO '${target.replace(/'/g, "''")}'`);
    }
    const backups = readdirSync(backupDir)
      .filter((name) => /^inkScript-\d{4}-\d{2}-\d{2}\.sqlite$/.test(name))
      .sort()
      .slice(0, -7);
    for (const name of backups) {
      try {
        unlinkSync(join(backupDir, name));
      } catch {
        // Keep the backup if Windows still has it open.
      }
    }
  } catch {
    // Backups must never prevent the application from starting.
  }
}

export function syncDefinitionFiles(db, dataDir) {
  seedDefinitionFiles(db, dataDir);
}

function seedDefinitionFiles(db, dataDir) {
  const now = new Date().toISOString();
  const defaultWorkspaceId = "WS-DEFAULT";
  db.prepare(`
    INSERT OR IGNORE INTO workspaces (id, name, path, created_at, updated_at)
    VALUES (?, '默认工作区', 'workspaces/WS-DEFAULT', ?, ?)
  `).run(defaultWorkspaceId, now, now);
  db.prepare(`
    UPDATE conversations
    SET workspace_id = ?
    WHERE workspace_id IS NULL OR workspace_id = ''
  `).run(defaultWorkspaceId);
  mkdirSync(join(dataDir, "workspaces", defaultWorkspaceId), { recursive: true });
  const legacySkillIds = [
    "genre-family-ethics",
    "nm16-regret-engine",
    "short-drama-episode-writer",
    "redline-checker",
    "continuity-reviewer",
    "genre-mystery"
  ];
  db.prepare(`
    DELETE FROM skills
    WHERE id IN (${legacySkillIds.map(() => "?").join(",")})
  `).run(...legacySkillIds);

  const presetDir = join(appRoot, "presets");
  if (existsSync(presetDir)) {
    // 预设种子统一走 preset-service：schema 校验、id/名称去重、默认唯一。
    createPresetService(db).seedFromDir(presetDir, now);
  }

  const skillRoot = join(appRoot, "skills");
  if (existsSync(skillRoot)) {
    const upsertSkill = db.prepare(`
      INSERT INTO skills (id, name, version, kind, enabled, scope, manifest_json, created_at, updated_at)
      VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
      ON CONFLICT(id) DO UPDATE SET
        name = excluded.name,
        version = excluded.version,
        kind = excluded.kind,
        scope = excluded.scope,
        manifest_json = excluded.manifest_json,
        updated_at = excluded.updated_at
    `);
    for (const entry of readdirSync(skillRoot, { withFileTypes: true })) {
      let manifest = null;
      if (entry.isDirectory()) {
        const manifestPath = join(skillRoot, entry.name, "skill.yaml");
        const skillMdPath = join(skillRoot, entry.name, "SKILL.md");
        if (existsSync(manifestPath)) {
          manifest = parseYaml(readFileSync(manifestPath, "utf8"));
        } else if (existsSync(skillMdPath)) {
          manifest = customSkillFromMarkdown(entry.name, readFileSync(skillMdPath, "utf8"));
        }
      } else if (entry.isFile() && entry.name.endsWith(".skills")) {
        const customName = entry.name.slice(0, -".skills".length);
        manifest = customSkillFromMarkdown(customName, readFileSync(join(skillRoot, entry.name), "utf8"));
      }
      if (!manifest) continue;
      upsertSkill.run(
        manifest.id,
        manifest.name,
        manifest.version || "1.0.0",
        manifest.kind || "knowledge",
        manifest.enabled === false ? 0 : 1,
        Array.isArray(manifest.stage) ? manifest.stage.join(" / ") : "",
        JSON.stringify(manifest),
        now,
        now
      );
    }
  }

  const benchmarkRows = [
    [
      "TBM-SCRIPT-001",
      "script-generation-rules",
      "创作模式结构与交付回归",
      "生成一个国内短剧项目的完整创作方案和剧本。",
      "必须覆盖选型、分集大纲、剧本、钩子、反转和红线自检。",
      JSON.stringify(["选型", "大纲", "剧本", "钩子", "反转", "红线"])
    ],
    [
      "TBM-SCRIPT-002",
      "script-generation-rules",
      "人物与格式回归",
      "检查一个分集大纲是否能进入正文生产。",
      "必须包含人物目标、冲突升级、场次格式和连续性检查。",
      JSON.stringify(["人物", "冲突", "场次", "连续性"])
    ],
    [
      "TBM-RESKIN-001",
      "short-drama-repair-reskin",
      "修复换皮骨架回归",
      "把视频转文字稿修复后执行完整换皮。",
      "必须包含修复版、换皮版、场头、人物行和旧名残留检查。",
      JSON.stringify(["修复", "换皮", "场头", "人物", "残留"])
    ],
    [
      "TBM-RESKIN-002",
      "short-drama-repair-reskin",
      "台词与格式回归",
      "检查换皮稿是否可以交付。",
      "必须检查对白改动率、语域越档、标红和骨架对照。",
      JSON.stringify(["对白", "语域", "标红", "骨架"])
    ]
  ];
  const insertBenchmark = db.prepare(`
    INSERT OR IGNORE INTO training_benchmarks (
      id, skill_id, title, input_text, expected_text, required_terms_json, created_at
    ) VALUES (?, ?, ?, ?, ?, ?, ?)
  `);
  for (const row of benchmarkRows) {
    insertBenchmark.run(row[0], row[1], row[2], row[3], row[4], row[5], now);
  }
}

export function customSkillFromMarkdown(fileName, content) {
  // 兼容旧入口：实际解析统一走 skill-metadata 解析器。
  return parseSkillMetadata({ fileName, content });
}

function seed(db) {
  const projectCount = db.prepare("SELECT COUNT(*) AS count FROM projects").get().count;
  if (!projectCount) {
    const timestamp = now();
    db.prepare(`
      INSERT INTO projects (id, title, status, requirement, formula, progress, score, similarity, created_at, updated_at)
      VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    `).run(
      "PRJ-000001",
      "你家那顿饭，我不再做了",
      "awaiting_human_review",
      "写一个 70 后女性看的，婆媳矛盾，女主隐藏身份，最后不原谅的后悔流短剧。",
      "EF01 × NM16 × CR03 × 家庭伦理 × ST08 × END06",
      72,
      87,
      0.42,
      timestamp,
      timestamp
    );
  }

  const knowledgeCount = db.prepare("SELECT COUNT(*) AS count FROM knowledge_sources").get().count;
  if (!knowledgeCount) {
    const timestamp = now();
    const insert = db.prepare(`
      INSERT INTO knowledge_sources (id, title, path, rights_status, allowed_use, status, metadata_json, created_at, updated_at)
      VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    `);
    const rows = [
      ["KB-000001", "v1.0 规则基线", "知识/v1.0规则基线", "owned", "full", "ready", { type: "rules" }],
      ["KB-000002", "亲家换锁我收回婚房", "内容/参考剧本/亲家换锁我收回婚房", "owned", "full", "ready", { type: "script", episodes: 80 }],
      ["KB-000003", "反对我，前夫肠子都悔青了", "内容/参考剧本/反对我，前夫肠子都悔青了", "owned", "full", "ready", { type: "script", episodes: 70 }],
      ["KB-000004", "她的清醒时分", "内容/参考剧本/她的清醒时分", "owned", "full", "ready", { type: "script", episodes: 78 }],
      ["KB-000005", "老婆请全家出国度假，回来后我离婚了", "内容/参考剧本/老婆请全家出国度假，回来后我离婚了", "owned", "full", "ready", { type: "script", episodes: 33 }],
      ["KB-000006", "月薪5000，给白月光15000", "内容/参考剧本/月薪5000，给白月光15000", "owned", "full", "blocked", { type: "script", episodes: 83, issue: "missing_episodes" }]
    ];
    const transaction = db.transaction(() => {
      for (const row of rows) insert.run(row[0], row[1], row[2], row[3], row[4], row[5], JSON.stringify(row[6]), timestamp, timestamp);
    });
    transaction();
  }

  const skillCount = db.prepare("SELECT COUNT(*) AS count FROM skills").get().count;
  if (!skillCount) {
    const timestamp = now();
    const insert = db.prepare(`
      INSERT INTO skills (id, name, version, kind, enabled, scope, manifest_json, created_at, updated_at)
      VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    `);
    const rows = [
      ["genre-family-ethics", "家庭伦理编剧", "1.0.0", "knowledge", 1, "选型 / 大纲 / 写作 / 审核", {}],
      ["nm16-regret-engine", "NM16 后悔流引擎", "1.0.0", "workflow", 1, "选型 / 大纲", {}],
      ["short-drama-episode-writer", "短剧单集写作", "1.0.0", "workflow", 1, "写作 / 重写", {}],
      ["redline-checker", "硬红线检查", "1.0.0", "rule", 1, "审核", {}],
      ["continuity-reviewer", "连续性审查", "1.0.0", "rule", 1, "审核", {}],
      ["genre-mystery", "悬疑编剧", "0.8.0", "knowledge", 0, "选型 / 大纲 / 写作", {}]
    ];
    const transaction = db.transaction(() => {
      for (const row of rows) insert.run(row[0], row[1], row[2], row[3], row[4], row[5], JSON.stringify(row[6]), timestamp, timestamp);
    });
    transaction();
  }
}

export function logAudit(db, actor, action, targetType = null, targetId = null, detail = {}, clientId = "host") {
  db.prepare(`
    INSERT INTO audit_logs (actor, action, target_type, target_id, detail_json, created_at, client_id)
    VALUES (?, ?, ?, ?, ?, ?, ?)
  `).run(actor, action, targetType, targetId, JSON.stringify(detail), now(), clientId);
}
