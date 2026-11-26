import { createHash } from "node:crypto";
import { parse as parseYaml } from "yaml";

/*
 * Skill 元数据解析器：显示名、描述、触发词一律优先取 skill.yaml / SKILL.md
 * frontmatter，缺失才回退文件名（只剥扩展名，不再对名称做字符串手术）。
 * 旧版靠「去编写前缀/类型后缀」拼触发词的做法收敛到 deriveSkillAliases：
 * 它只生成检索别名，不参与显示名构造。
 */

export function splitFrontmatter(content) {
  const text = String(content || "");
  if (!text.startsWith("---")) return { frontmatter: {}, body: text };
  const end = text.indexOf("\n---", 3);
  if (end < 0) return { frontmatter: {}, body: text };
  let frontmatter = {};
  try {
    frontmatter = parseYaml(text.slice(3, end).trim()) || {};
  } catch {
    frontmatter = {};
  }
  return { frontmatter, body: text.slice(end + 4).trim() };
}

export function cleanSkillFileBase(fileName) {
  return String(fileName || "")
    .replace(/\.skills$/i, "")
    .replace(/\.(md|markdown|ya?ml)$/i, "")
    .trim();
}

export function normalizeSkillName(name) {
  // 去重口径：忽略全部空白与大小写，"悬疑 编剧" 与 "悬疑编剧" 视为同名。
  return String(name || "").replace(/\s+/g, "").toLowerCase();
}

export function skillContentHash(content) {
  return createHash("sha256").update(String(content || ""), "utf8").digest("hex");
}

/** 由显示名派生检索别名（仅用于 triggers 兜底，不影响显示名）。 */
export function deriveSkillAliases(name) {
  const aliases = [];
  let alias = String(name || "").trim();
  if (alias.startsWith("编写")) alias = alias.slice(2);
  if (alias.endsWith("类型")) alias = alias.slice(0, -2);
  if (alias && alias !== name) aliases.push(alias);
  return aliases;
}

export function parseSkillMetadata({ fileName = "", content = "", manifest = null } = {}) {
  const { frontmatter, body } = splitFrontmatter(content);
  const meta = manifest && typeof manifest === "object" ? manifest : frontmatter;
  const fileBase = cleanSkillFileBase(fileName);
  const name = String(meta.name || fileBase || "未命名技能").trim();
  const id = meta.id
    || `custom-${createHash("sha1").update(fileBase || name).digest("hex").slice(0, 10)}`;
  const triggers = Array.isArray(meta.triggers) && meta.triggers.length
    ? meta.triggers.map(String)
    : [name, ...deriveSkillAliases(name)];
  return {
    id: String(id),
    name,
    description: String(meta.description || ""),
    version: String(meta.version || "1.0.0"),
    kind: String(meta.kind || "knowledge"),
    stage: Array.isArray(meta.stage) ? meta.stage : ["selection", "outline", "draft", "review"],
    triggers,
    intents: Array.isArray(meta.intents) ? meta.intents : ["create_script", "benchmark_script"],
    enabled: meta.enabled !== false,
    prompt: body
  };
}

/** 导入去重判定：归一化名称相同或内容哈希相同即视为重复。 */
export function isDuplicateSkill(candidate, existing) {
  const candidateName = normalizeSkillName(candidate?.name);
  const candidateHash = candidate?.contentHash || (candidate?.content ? skillContentHash(candidate.content) : "");
  for (const item of existing || []) {
    if (candidateName && normalizeSkillName(item?.name) === candidateName) {
      return { duplicate: true, reason: "name", matched: item };
    }
    const itemHash = item?.contentHash || (item?.content ? skillContentHash(item.content) : "");
    if (candidateHash && itemHash && candidateHash === itemHash) {
      return { duplicate: true, reason: "content", matched: item };
    }
  }
  return { duplicate: false, reason: null, matched: null };
}
