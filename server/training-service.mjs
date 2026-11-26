import { createHash } from "node:crypto";
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";

/*
 * 多客户机产生的项目样本先进入 staging，经主编审核后才进入 Gold 并参与后续提示词。
 * 文件按 Skill 分目录保存，发布版本不会被单台客户机的本地数据直接覆盖。
 */
const trainingSkillIds = {
  benchmark: "short-drama-repair-reskin",
  creation: "script-generation-rules"
};

function compact(value, limit = 2000) {
  return String(value || "").replace(/\s+/g, " ").trim().slice(0, limit);
}

function parseJson(value, fallback) {
  try {
    return JSON.parse(value || "");
  } catch {
    return fallback;
  }
}

function safeSkillId(value) {
  const skillId = String(value || "").trim();
  if (!/^[a-zA-Z0-9_-]+$/.test(skillId)) throw new Error("Invalid training skill id");
  return skillId;
}

export function trainingSkillForMode(mode, presetId = "") {
  if (presetId === "benchmark-mode" || /对标/.test(String(mode || ""))) {
    return trainingSkillIds.benchmark;
  }
  return trainingSkillIds.creation;
}

export function ensureTrainingRoot(dataDir) {
  const root = join(dataDir, "training");
  mkdirSync(root, { recursive: true });
  return root;
}

function skillTrainingRoot(dataDir, skillId) {
  const root = join(ensureTrainingRoot(dataDir), safeSkillId(skillId));
  mkdirSync(join(root, "staging"), { recursive: true });
  mkdirSync(join(root, "approved"), { recursive: true });
  mkdirSync(join(root, "gold"), { recursive: true });
  return root;
}

function sampleFingerprint(options) {
  return createHash("sha256")
    .update([
      options.skillId,
      options.sourceConversationId || "",
      options.sourceProjectId || "",
      compact(options.afterText, 5000)
    ].join("\n"))
    .digest("hex");
}

function writeSampleFile(dataDir, sample) {
  const root = skillTrainingRoot(dataDir, sample.skill_id || sample.skillId);
  const folder = sample.status === "approved" ? "approved" : "staging";
  writeFileSync(
    join(root, folder, `${sample.id}.json`),
    JSON.stringify(sample, null, 2),
    "utf8"
  );
}

function mapSample(row) {
  if (!row) return null;
  return {
    ...row,
    tags: parseJson(row.tags_json, []),
    quality_score: row.quality_score == null ? null : Number(row.quality_score)
  };
}

export function createTrainingSampleFromProject(db, dataDir, options) {
  const skillId = safeSkillId(options.skillId || trainingSkillForMode(options.mode, options.presetId));
  const beforeText = compact(options.beforeText, 5000);
  const afterText = String(options.afterText || "").trim();
  if (!afterText) return null;
  const fingerprint = sampleFingerprint({
    skillId,
    sourceConversationId: options.sourceConversationId,
    sourceProjectId: options.sourceProjectId,
    afterText
  });
  const existing = db.prepare("SELECT * FROM training_samples WHERE fingerprint = ?").get(fingerprint);
  if (existing) return { ...mapSample(existing), duplicate: true };

  const timestamp = new Date().toISOString();
  const id = `TRS-${createHash("sha256").update(fingerprint).digest("hex").slice(0, 12).toUpperCase()}`;
  const sample = {
    id,
    skill_id: skillId,
    client_id: String(options.clientId || "host"),
    source_type: String(options.sourceType || "completed_project"),
    source_project_id: options.sourceProjectId || null,
    source_conversation_id: options.sourceConversationId || null,
    sample_type: options.sampleType === "negative" ? "negative" : "positive",
    title: compact(options.title || options.sourceProjectId || "未命名训练样本", 160),
    before_text: beforeText,
    after_text: afterText,
    reasoning: String(options.reasoning || "").trim(),
    tags_json: JSON.stringify(Array.isArray(options.tags) ? options.tags : []),
    quality_score: Number.isFinite(Number(options.qualityScore)) ? Number(options.qualityScore) : null,
    status: "staging",
    reviewer: null,
    review_note: null,
    release_version: null,
    fingerprint,
    created_at: timestamp,
    updated_at: timestamp,
    reviewed_at: null
  };
  db.prepare(`
    INSERT INTO training_samples (
      id, skill_id, client_id, source_type, source_project_id, source_conversation_id,
      sample_type, title, before_text, after_text, reasoning, tags_json, quality_score, status,
      reviewer, review_note, release_version, fingerprint, created_at, updated_at, reviewed_at
    ) VALUES (
      @id, @skill_id, @client_id, @source_type, @source_project_id, @source_conversation_id,
      @sample_type, @title, @before_text, @after_text, @reasoning, @tags_json, @quality_score, @status,
      @reviewer, @review_note, @release_version, @fingerprint, @created_at, @updated_at, @reviewed_at
    )
  `).run(sample);
  const mapped = mapSample(sample);
  writeSampleFile(dataDir, mapped);
  return { ...mapped, duplicate: false };
}

export function listTrainingSamples(db, filters = {}) {
  const values = [];
  const where = [];
  if (filters.status) {
    where.push("status = ?");
    values.push(String(filters.status));
  }
  if (filters.skillId) {
    where.push("skill_id = ?");
    values.push(safeSkillId(filters.skillId));
  }
  if (filters.clientId) {
    where.push("client_id = ?");
    values.push(String(filters.clientId));
  }
  const limit = Math.max(1, Math.min(Number(filters.limit) || 100, 500));
  values.push(limit);
  return db.prepare(`
    SELECT * FROM training_samples
    ${where.length ? `WHERE ${where.join(" AND ")}` : ""}
    ORDER BY created_at DESC
    LIMIT ?
  `).all(...values).map(mapSample);
}

export function getTrainingSample(db, id) {
  return mapSample(
    db.prepare("SELECT * FROM training_samples WHERE id = ?").get(String(id || ""))
  );
}

export function reviewTrainingSample(db, dataDir, id, options = {}) {
  const decision = options.decision === "approved" ? "approved" : "rejected";
  const current = db.prepare("SELECT * FROM training_samples WHERE id = ?").get(id);
  if (!current) throw new Error("Training sample not found");
  const timestamp = new Date().toISOString();
  const targetSkillId = options.targetSkillId
    ? safeSkillId(options.targetSkillId)
    : current.skill_id;
  const sampleType = options.sampleType === "negative"
    ? "negative"
    : options.sampleType === "positive"
      ? "positive"
      : current.sample_type;
  db.prepare(`
    UPDATE training_samples
    SET skill_id = ?, sample_type = ?, status = ?, reviewer = ?, review_note = ?, reviewed_at = ?, updated_at = ?
    WHERE id = ?
  `).run(
    targetSkillId,
    sampleType,
    decision,
    String(options.reviewer || "主编"),
    String(options.reviewNote || ""),
    timestamp,
    timestamp,
    id
  );
  const updated = mapSample(db.prepare("SELECT * FROM training_samples WHERE id = ?").get(id));
  writeSampleFile(dataDir, updated);
  return updated;
}

function nextReleaseVersion(db, skillId) {
  const latest = db.prepare(`
    SELECT version FROM training_releases
    WHERE skill_id = ? AND status = 'published'
    ORDER BY published_at DESC, created_at DESC
    LIMIT 1
  `).get(skillId);
  const match = String(latest?.version || "").match(/^v?(\d+)\.(\d+)\.(\d+)$/);
  if (!match) return "v1.0.0";
  return `v${match[1]}.${Number(match[2]) + 1}.0`;
}

function benchmarkGate(db, skillId, samples) {
  const benchmarks = db.prepare(
    "SELECT * FROM training_benchmarks WHERE skill_id = ? ORDER BY created_at"
  ).all(skillId);
  if (!benchmarks.length) return { pass: false, checked: 0, failures: ["没有回归测试集"] };
  const failures = [];
  for (const benchmark of benchmarks) {
    const terms = parseJson(benchmark.required_terms_json, []);
    const covered = samples.some((sample) => (
      terms.every((term) => String(sample.after_text || "").includes(String(term)))
    ));
    if (!covered) failures.push(benchmark.title);
  }
  return { pass: failures.length === 0, checked: benchmarks.length, failures };
}

function writeActiveTrainingRelease(dataDir, skillId, release, samples) {
  const root = skillTrainingRoot(dataDir, skillId);
  const active = {
    skillId,
    version: release.version,
    sampleCount: samples.length,
    updatedAt: release.published_at,
    examples: samples.map((sample) => ({
      id: sample.id,
      title: sample.title,
      sampleType: sample.sample_type,
      qualityScore: sample.quality_score,
      tags: sample.tags,
      before: compact(sample.before_text, 1600),
      after: compact(sample.after_text, 3200),
      reasoning: compact(sample.reasoning, 1600)
    }))
  };
  writeFileSync(join(root, "active.json"), JSON.stringify(active, null, 2), "utf8");
  return active;
}

export function publishTrainingRelease(db, dataDir, options = {}) {
  const skillId = safeSkillId(options.skillId);
  const allApproved = db.prepare(`
    SELECT * FROM training_samples
    WHERE skill_id = ? AND status = 'approved'
    ORDER BY reviewed_at, created_at
  `).all(skillId).map(mapSample);
  const samples = allApproved.filter((sample) => !sample.release_version);
  if (!samples.length) throw new Error("没有尚未发布的新训练样本");
  const benchmark = benchmarkGate(
    db,
    skillId,
    allApproved.filter((sample) => sample.sample_type !== "negative")
  );
  if (!benchmark.pass) {
    throw new Error(`回归测试未通过：${benchmark.failures.join("、") || "未知原因"}`);
  }
  const version = nextReleaseVersion(db, skillId);
  const timestamp = new Date().toISOString();
  const id = `TRL-${createHash("sha256")
    .update(`${skillId}:${version}:${timestamp}`)
    .digest("hex")
    .slice(0, 12)
    .toUpperCase()}`;
  const release = {
    id,
    skill_id: skillId,
    version,
    status: "published",
    sample_count: samples.length,
    benchmark_pass: 1,
    changelog: String(options.changelog || `审核通过并发布 ${samples.length} 个样本`),
    created_at: timestamp,
    published_at: timestamp
  };
  const root = skillTrainingRoot(dataDir, skillId);
  db.transaction(() => {
    db.prepare(`
      INSERT INTO training_releases (
        id, skill_id, version, status, sample_count, benchmark_pass,
        changelog, created_at, published_at
      ) VALUES (
        @id, @skill_id, @version, @status, @sample_count, @benchmark_pass,
        @changelog, @created_at, @published_at
      )
    `).run(release);
    const update = db.prepare(`
      UPDATE training_samples
      SET release_version = ?, updated_at = ?
      WHERE skill_id = ? AND status = 'approved' AND (release_version IS NULL OR release_version = '')
    `);
    update.run(version, timestamp, skillId);
  })();

  writeFileSync(
    join(root, "gold", `${version}.jsonl`),
    samples.map((sample) => JSON.stringify({ ...sample, release_version: version })).join("\n"),
    "utf8"
  );
  const active = writeActiveTrainingRelease(dataDir, skillId, release, allApproved);
  writeFileSync(
    join(root, "manifest.json"),
    JSON.stringify({
      skillId,
      activeVersion: version,
      sampleCount: allApproved.length,
      newSampleCount: samples.length,
      benchmarkChecked: benchmark.checked,
      updatedAt: timestamp
    }, null, 2),
    "utf8"
  );
  return { release, active };
}

export function getActiveTrainingContext(dataDir, skillId) {
  if (!dataDir || !skillId) return null;
  const path = join(ensureTrainingRoot(dataDir), safeSkillId(skillId), "active.json");
  if (!existsSync(path)) return null;
  try {
    const active = JSON.parse(readFileSync(path, "utf8"));
    return {
      ...active,
      examples: Array.isArray(active.examples) ? active.examples.slice(0, 8) : []
    };
  } catch {
    return null;
  }
}

export function getTrainingOverview(db, dataDir) {
  const counts = db.prepare(`
    SELECT status, COUNT(*) AS count
    FROM training_samples
    GROUP BY status
  `).all();
  const releases = db.prepare(`
    SELECT * FROM training_releases
    ORDER BY published_at DESC, created_at DESC
    LIMIT 30
  `).all();
  const benchmarks = db.prepare(`
    SELECT skill_id, COUNT(*) AS count
    FROM training_benchmarks
    GROUP BY skill_id
  `).all();
  const today = new Date().toISOString().slice(0, 10);
  const todayCount = db.prepare(`
    SELECT COUNT(*) AS count
    FROM training_samples
    WHERE substr(created_at, 1, 10) = ?
  `).get(today).count;
  const clientBreakdown = db.prepare(`
    SELECT client_id, COUNT(*) AS count,
      SUM(CASE WHEN status = 'staging' THEN 1 ELSE 0 END) AS staging
    FROM training_samples
    GROUP BY client_id
    ORDER BY count DESC
  `).all();
  const projectLearning = db.prepare(`
    SELECT COUNT(*) AS count
    FROM knowledge_sources
    WHERE path LIKE '项目/%'
  `).get().count;
  const overviewSample = (sample) => ({
    id: sample.id,
    skill_id: sample.skill_id,
    client_id: sample.client_id,
    title: sample.title,
    sample_type: sample.sample_type,
    before_text: compact(sample.before_text, 500),
    tags: sample.tags,
    quality_score: sample.quality_score,
    status: sample.status,
    release_version: sample.release_version,
    created_at: sample.created_at,
    reviewed_at: sample.reviewed_at
  });
  return {
    dataDir,
    today,
    todayCount,
    projectLearning,
    clientBreakdown,
    counts: Object.fromEntries(counts.map((item) => [item.status, item.count])),
    releases,
    benchmarks,
    staging: listTrainingSamples(db, { status: "staging", limit: 100 }).map(overviewSample),
    approved: listTrainingSamples(db, { status: "approved", limit: 100 }).map(overviewSample)
  };
}

export function createTrainingBenchmark(db, options = {}) {
  const skillId = safeSkillId(options.skillId);
  const title = compact(options.title, 160);
  const inputText = String(options.inputText || "").trim();
  if (!title || !inputText) throw new Error("title and inputText are required");
  const id = `TBM-${createHash("sha256")
    .update(`${skillId}:${title}:${inputText}`)
    .digest("hex")
    .slice(0, 12)
    .toUpperCase()}`;
  const timestamp = new Date().toISOString();
  db.prepare(`
    INSERT INTO training_benchmarks (
      id, skill_id, title, input_text, expected_text, required_terms_json, created_at
    ) VALUES (?, ?, ?, ?, ?, ?, ?)
    ON CONFLICT(id) DO UPDATE SET
      title = excluded.title,
      input_text = excluded.input_text,
      expected_text = excluded.expected_text,
      required_terms_json = excluded.required_terms_json
  `).run(
    id,
    skillId,
    title,
    inputText,
    String(options.expectedText || ""),
    JSON.stringify(Array.isArray(options.requiredTerms) ? options.requiredTerms : []),
    timestamp
  );
  return db.prepare("SELECT * FROM training_benchmarks WHERE id = ?").get(id);
}

export function listTrainingBenchmarks(db, skillId) {
  return db.prepare(`
    SELECT * FROM training_benchmarks
    WHERE skill_id = ?
    ORDER BY created_at
  `).all(safeSkillId(skillId)).map((row) => ({
    ...row,
    required_terms: parseJson(row.required_terms_json, [])
  }));
}
