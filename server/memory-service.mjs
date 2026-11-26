import { existsSync, mkdirSync, readFileSync, readdirSync, statSync, writeFileSync } from "node:fs";
import { join, relative, sep } from "node:path";
import {
  classifyMemoryType,
  contentHash,
  extractCardMeta,
  judgeDuplicate,
  normalizeTitleKey,
  scoreCandidateMemory
} from "./memory-core.mjs";
import { cardIdFor, createMemoryIndex } from "./memory-index.mjs";

/*
 * 长期记忆：Markdown 卡片是唯一事实源，SQLite 索引层（memory-index）只做可重建的
 * 结构化索引与混合检索。保存管线已程序化（memory-core 的评分/去重/推翻判定），
 * 00-System 下的规则文件只保留给人看的说明，内容与代码管线保持一致。
 */
const systemFiles = {
  "AGENTS.md": `# Local Markdown Memory rules

Markdown is the only long-term source of truth. SQLite keeps a rebuildable index
(memory_cards / FTS5 chunks / optional embeddings) over the cards.

Retrieval is programmatic: hybrid FTS5-BM25 + vector search fused with RRF,
weighted by importance, recency decay and access counts. The engine injects the
top 3-5 relevant cards into a conversation; do not scan the whole vault manually.

Saving is programmatic too: candidates are scored (see Value-Filter), duplicates
are merged into the existing card, and overturned decisions supersede the old card
instead of coexisting with it. Never save secrets.
`,
  "00-System/Boot.md": `# Boot

新任务开始前读取本文件、Active-Context 和 Hot-Index。
不要默认扫描整个知识库。
默认启用 Quiet Mode，不主动展示检索过程。
`,
  "00-System/Active-Context.md": `# Active Context

- Focus: none
- State: new workspace
- Next action: create or select a project
- Updated: ${new Date().toISOString()}
`,
  "00-System/Hot-Index.md": `# Hot Index

> High-frequency retrieval entry. Auto-rebuilt by the memory engine from index scores.

No topics yet.
`,
  "00-System/Memory-Index.md": `# Memory Index

> Global topic map. Search this file only when Hot Index has no match.

No topics yet.
`,
  "00-System/Value-Filter.md": `# Value Filter（与代码管线一致，见 server/memory-core.mjs）

候选记忆按五维打分（每维 0-2，总分 0-10）：Longevity / Reusability /
Actionability / Uniqueness / Completeness；importance = total/10 + 类型微调
（decision +0.08、preference +0.06、project +0.03、event -0.05）。

路由：total >= 6 落卡；4-5 进 Memory Queue；<= 3 丢弃。
用户明确要求「记住/记录」时直接落卡。含密码/密钥/token 等敏感词一律丢弃。
`,
  "00-System/Dedup-Rules.md": `# Dedup Rules（与代码管线一致）

落卡前程序化判重（server/memory-core.mjs judgeDuplicate）：
1. content_hash 完全相同 -> 视为重复，不重复落卡；
2. 标题归一键相同或正文相似度 >= 0.86 -> 更新原卡（Updated 刷新、评分取高者）；
3. 新内容含推翻信号（推翻/改掉/不再/废弃）且旧卡是 decision -> 新卡落盘，
   旧卡在索引中标记 superseded_by，不再参与检索，不与新卡并存矛盾。
`,
  "00-System/Checkpoint-Rules.md": `# Checkpoint Rules

Record only real completed work, decisions, blockers, verification and the next action.
Never save raw conversation by default.
`,
  "00-System/Memory-Queue.md": `# Memory Queue

No pending items.
`
};

const contentDirectories = [
  "01-Inbox",
  "02-Projects",
  "03-Knowledge",
  "04-Content",
  "05-Prompts",
  "06-Business",
  "90-Archive"
];

export function ensureMemoryVault(workspacePath) {
  const vault = join(workspacePath, ".inkScript", "memory");
  mkdirSync(vault, { recursive: true });
  for (const directory of contentDirectories) {
    mkdirSync(join(vault, directory), { recursive: true });
  }
  for (const [relativePath, content] of Object.entries(systemFiles)) {
    const target = join(vault, relativePath);
    mkdirSync(join(target, ".."), { recursive: true });
    if (!existsSync(target)) writeFileSync(target, content, "utf8");
  }
  return vault;
}

export function readMemoryBootstrap(workspacePath) {
  const vault = ensureMemoryVault(workspacePath);
  const read = (relativePath) => {
    const path = join(vault, relativePath);
    return existsSync(path) ? readFileSync(path, "utf8") : "";
  };
  const cards = countMarkdownCards(vault);
  return {
    vault,
    agents: read("AGENTS.md"),
    boot: read("00-System/Boot.md"),
    activeContext: read("00-System/Active-Context.md"),
    hotIndex: read("00-System/Hot-Index.md"),
    memoryIndex: read("00-System/Memory-Index.md"),
    cards
  };
}

function countMarkdownCards(vault) {
  return scanVaultCards(vault).length;
}

function parseImportance(content, meta) {
  const importanceMatch = content.match(/^- Importance:\s*([0-9.]+)/m);
  if (importanceMatch) return Math.min(1, Math.max(0, Number(importanceMatch[1]) || 0));
  const scoreMatch = content.match(/^- Value Score:\s*(\d+(?:\.\d+)?)\s*\/\s*10/m);
  if (scoreMatch) return Math.min(1, Math.max(0, (Number(scoreMatch[1]) || 0) / 10));
  return scoreCandidateMemory(content, { type: meta.type }).importance;
}

/* 扫描 vault 内容目录，得到索引同步与判重共用的卡片清单。 */
export function scanVaultCards(vault) {
  const cards = [];
  for (const directory of contentDirectories) {
    const root = join(vault, directory);
    if (!existsSync(root)) continue;
    const walk = (path) => {
      for (const entry of readdirSync(path, { withFileTypes: true })) {
        const full = join(path, entry.name);
        if (entry.isDirectory()) {
          walk(full);
          continue;
        }
        if (!entry.name.endsWith(".md")) continue;
        const content = readFileSync(full, "utf8");
        const meta = extractCardMeta(content, entry.name.replace(/\.md$/, ""));
        let stat = null;
        try {
          stat = statSync(full);
        } catch {
          stat = null;
        }
        const mtime = stat ? stat.mtime.toISOString() : new Date().toISOString();
        cards.push({
          path: relative(vault, full).split(sep).join("/"),
          title: meta.title,
          type: meta.type,
          tags: meta.tags,
          importance: parseImportance(content, meta),
          createdAt: stat?.birthtime ? stat.birthtime.toISOString() : mtime,
          updatedAt: meta.updatedAt || mtime,
          content,
          contentHash: contentHash(content)
        });
      }
    };
    walk(root);
  }
  return cards;
}

function safeTitle(value, fallback) {
  const title = String(value || fallback)
    .replace(/[<>:"/\\|?*\u0000-\u001f]/g, "-")
    .replace(/\s+/g, " ")
    .trim()
    .slice(0, 80);
  return title || fallback;
}

function buildCardContent({ title, type, score, conversation, recent, lastUser, timestamp }) {
  return [
    "# " + title,
    "",
    "## 一句话结论",
    "",
    lastUser?.content || "本次会话形成阶段性结论。",
    "",
    "## 关键决策",
    "",
    ...recent.filter((message) => message.role === "assistant").slice(-3).map((message) => `- ${message.content.split(/\r?\n/)[0]}`),
    "",
    "## 下一步行动",
    "",
    "- 继续当前项目并核对本次记录。",
    "",
    "## 元数据",
    "",
    `- Source: conversation/${conversation.id}`,
    `- Updated: ${timestamp}`,
    `- Type: ${type}`,
    `- Value Score: ${score.total}/10`,
    `- Importance: ${score.importance}`,
    `- Tags: InkScript 墨剧工坊, 项目记忆`
  ].join("\n");
}

const EXPLICIT_SAVE_RE = /记住|记一下|记录一下|记录这个|记录这条|保存这|保存一下|帮我记/;

/*
 * 程序化保存管线：评分路由（save/queue/discard）-> 判重（exact 跳过 / near 更新原卡 /
 * supersede 落新卡并标记旧卡）-> 更新索引文件。index 可选：传入 memory-index 实例时
 * supersede 标记与 Hot-Index 重建走索引层；不传时纯文件模式（单测与兼容路径）。
 */
export function captureConversation(workspacePath, conversation, messages, { index = null, workspaceKey = null } = {}) {
  const vault = ensureMemoryVault(workspacePath);
  const recent = messages.slice(-8);
  const source = recent.map((message) => `${message.role}: ${message.content}`).join("\n\n");
  const lastUser = [...messages].reverse().find((message) => message.role === "user");
  const title = safeTitle(lastUser?.content, conversation.title || "项目检查点");
  const timestamp = new Date().toISOString();
  const type = classifyMemoryType(source);
  const score = scoreCandidateMemory(source, { type });

  if (score.sensitive) {
    return { saved: false, queued: false, discarded: true, score, type };
  }
  const explicit = lastUser ? EXPLICIT_SAVE_RE.test(lastUser.content) : false;
  const route = explicit ? "save" : score.route;
  if (route === "discard") {
    return { saved: false, queued: false, discarded: true, score, type };
  }
  if (route === "queue") {
    appendQueue(vault, title, score, timestamp, source);
    return { saved: false, queued: true, score, type };
  }

  const cardContent = buildCardContent({ title, type, score, conversation, recent, lastUser, timestamp });
  const existing = scanVaultCards(vault).map((card) => ({
    id: card.path,
    contentHash: card.contentHash,
    titleKey: normalizeTitleKey(card.title),
    text: card.content,
    type: card.type,
    importance: card.importance,
    path: card.path
  }));
  const verdict = judgeDuplicate(
    { hash: contentHash(cardContent), titleKey: normalizeTitleKey(title), text: source },
    existing
  );

  if (verdict.kind === "exact") {
    return { saved: false, queued: false, duplicate: true, score, type, path: join(vault, verdict.targetId) };
  }

  const directory = /知识|方法|规则|模板/.test(source) ? "03-Knowledge" : "02-Projects";

  if (verdict.kind === "near") {
    const targetPath = verdict.targetId;
    const old = existing.find((card) => card.id === targetPath);
    const mergedScore = {
      ...score,
      total: Math.max(score.total, Math.round((old?.importance || 0) * 10)),
      importance: Math.max(score.importance, old?.importance || 0)
    };
    const merged = buildCardContent({
      title: old ? safeTitle(oldTitleOf(vault, targetPath), title) : title,
      type,
      score: mergedScore,
      conversation,
      recent,
      lastUser,
      timestamp
    });
    writeFileSync(join(vault, targetPath), merged, "utf8");
    updateIndexes(vault, title, targetPath.split("/")[0], targetPath.split("/").pop(), mergedScore, timestamp, targetPath);
    return { saved: true, queued: false, updated: true, score: mergedScore, type, path: join(vault, targetPath) };
  }

  const fileName = `${title.slice(0, 40)}-${Date.now()}.md`;
  const target = join(vault, directory, fileName);
  writeFileSync(target, cardContent, "utf8");
  updateIndexes(vault, title, directory, fileName, score, timestamp);

  let supersededPath = null;
  if (verdict.kind === "supersede") {
    supersededPath = verdict.targetId;
    if (index && workspaceKey) {
      index.syncCards(workspaceKey, scanVaultCards(vault));
      index.markSuperseded(
        workspaceKey,
        cardIdFor(workspaceKey, supersededPath),
        cardIdFor(workspaceKey, `${directory}/${fileName}`)
      );
    }
    try {
      const oldFile = join(vault, supersededPath);
      const oldContent = readFileSync(oldFile, "utf8");
      writeFileSync(oldFile, `${oldContent.trimEnd()}\n- Superseded-By: ${directory}/${fileName}\n`, "utf8");
    } catch {
      // 旧卡文件层标注失败不阻断新卡落盘，索引层标记已生效。
    }
  }
  return { saved: true, queued: false, superseded: supersededPath, score, type, path: target };
}

function oldTitleOf(vault, relativePath) {
  try {
    const content = readFileSync(join(vault, relativePath), "utf8");
    return extractCardMeta(content, "").title;
  } catch {
    return "";
  }
}

function appendQueue(vault, title, score, timestamp, source) {
  const path = join(vault, "00-System", "Memory-Queue.md");
  const current = existsSync(path) ? readFileSync(path, "utf8") : "# Memory Queue\n";
  writeFileSync(path, `${current.trimEnd()}\n\n## ${title}\n\n- Score: ${score.total}/10\n- Updated: ${timestamp}\n- Summary: ${source.slice(0, 300)}\n`, "utf8");
}

function updateIndexes(vault, title, directory, fileName, score, timestamp, relativeOverride = null) {
  const relativePath = relativeOverride || `${directory}/${fileName}`.split(sep).join("/");
  const memoryIndex = join(vault, "00-System", "Memory-Index.md");
  const current = existsSync(memoryIndex) ? readFileSync(memoryIndex, "utf8") : "# Memory Index\n";
  const entry = `\n### ${title}\n\n- Path: \`${relativePath}\`\n- Triggers: ${title}\n- Conclusion: ${title}\n- Updated: ${timestamp}\n`;
  writeFileSync(memoryIndex, `${current.trimEnd()}\n${entry}`, "utf8");

  const active = join(vault, "00-System", "Active-Context.md");
  writeFileSync(active, [
    "# Active Context",
    "",
    `- Focus: ${relativePath}`,
    `- State: ${title}`,
    "- Next action: continue the current project",
    `- Updated: ${timestamp}`
  ].join("\n"), "utf8");

  if (score.total >= 9) {
    const hot = join(vault, "00-System", "Hot-Index.md");
    const existing = existsSync(hot) ? readFileSync(hot, "utf8") : "# Hot Index\n";
    writeFileSync(hot, `${existing.trimEnd()}\n\n### ${title}\n\n- Path: \`${relativePath}\`\n- Trigger: ${title}\n`, "utf8");
  }
}

/* Hot-Index 由程序按索引分数自动重建（重要性 × 衰减 × 访问），不再靠模型手写。 */
export function rebuildHotIndex(workspacePath, index) {
  const vault = ensureMemoryVault(workspacePath);
  const hot = index.hotList(workspacePath, { limit: 10 });
  const lines = [
    "# Hot Index",
    "",
    "> High-frequency retrieval entry. Auto-rebuilt by the memory engine from index scores.",
    ""
  ];
  if (!hot.length) lines.push("No topics yet.");
  for (const item of hot) {
    lines.push(
      `### ${item.title}`,
      "",
      `- Path: \`${item.path}\``,
      `- Type: ${item.type}`,
      `- Score: ${item.score.toFixed(3)}`,
      ""
    );
  }
  writeFileSync(join(vault, "00-System", "Hot-Index.md"), lines.join("\n"), "utf8");
  return hot;
}

/*
 * 记忆引擎：把 vault 扫描、索引同步、混合召回、保存与整合串成服务层。
 * embedder 可空：为空或调用失败时召回自动降级为纯 FTS5，不报错。
 */
export function createMemoryEngine(db, { embedder = null } = {}) {
  const index = createMemoryIndex(db, { embedder });
  const lastSyncAt = new Map();

  function syncVault(workspacePath, { force = false } = {}) {
    const vault = ensureMemoryVault(workspacePath);
    const nowMs = Date.now();
    if (!force && nowMs - (lastSyncAt.get(workspacePath) || 0) < 5000) {
      return { skipped: true };
    }
    lastSyncAt.set(workspacePath, nowMs);
    const result = index.syncCards(workspacePath, scanVaultCards(vault));
    // 补向量是尽力而为的后台动作，失败静默降级。
    index.embedPending(workspacePath).catch(() => {});
    return result;
  }

  async function recall(workspacePath, query, { limit = 5 } = {}) {
    syncVault(workspacePath);
    let queryEmbedding = null;
    if (embedder) {
      try {
        const vectors = await embedder.embed([String(query || "").slice(0, 2000)]);
        queryEmbedding = vectors?.[0] || null;
      } catch {
        queryEmbedding = null;
      }
    }
    return index.search(workspacePath, query, { limit, queryEmbedding });
  }

  function capture(workspacePath, conversation, messages) {
    syncVault(workspacePath, { force: true });
    const result = captureConversation(workspacePath, conversation, messages, {
      index,
      workspaceKey: workspacePath
    });
    syncVault(workspacePath, { force: true });
    if (result.saved) rebuildHotIndex(workspacePath, index);
    return result;
  }

  function consolidate(workspacePath, options = {}) {
    syncVault(workspacePath, { force: true });
    const result = index.consolidate(workspacePath, options);
    rebuildHotIndex(workspacePath, index);
    return result;
  }

  function stats(workspacePath) {
    syncVault(workspacePath);
    return index.stats(workspacePath);
  }

  return { index, syncVault, recall, capture, consolidate, stats };
}
