import { createHash } from "node:crypto";
import { existsSync, readFileSync } from "node:fs";
import { join } from "node:path";
import {
  createProjectKnowledgeBase,
  upsertGeneratedKnowledgeAsset
} from "./knowledge-service.mjs";
import {
  createTrainingSampleFromProject,
  trainingSkillForMode
} from "./training-service.mjs";

/*
 * 项目完成时生成两份额外数据：可检索的项目知识库，以及待审核的训练样本。
 * 这一步失败不应该回滚已经交付的剧本文件，只记录告警供后续补跑。
 */
function compact(value, limit = 1200) {
  return String(value || "").replace(/\s+/g, " ").trim().slice(0, limit);
}

function extractSection(content, heading) {
  const pattern = new RegExp(`(?:^|\\n)##\\s*${heading}\\s*\\n([\\s\\S]*?)(?=\\n##\\s+|$)`, "i");
  const match = String(content || "").match(pattern);
  return match?.[1]?.trim() || "";
}

function extractTitle(messages, assistantContent, conversation) {
  const combined = [
    ...messages.map((message) => message.content),
    assistantContent
  ].join("\n");
  const patterns = [
    /(?:暂用剧名|剧名|项目名称)\s*[：:]\s*《([^》\n]{2,40})》/i,
    /^#\s*《([^》\n]{2,40})》/m,
    /《([^》\n]{2,40})》/
  ];
  for (const pattern of patterns) {
    const match = combined.match(pattern);
    if (match?.[1]) return compact(match[1], 80);
  }
  return compact(conversation.title === "新对话" ? "未命名剧本" : conversation.title, 80) || "未命名剧本";
}

function extractScore(content) {
  const match = String(content || "").match(/(?:质量评分|综合评分|评分|得分)\s*[：:]\s*(\d{1,3})/);
  if (!match) return null;
  const score = Number(match[1]);
  return Number.isFinite(score) ? score : null;
}

function evidenceLines(content, keyword, limit = 2) {
  return String(content || "")
    .split(/[。！？\n]/)
    .map((line) => line.trim())
    .filter((line) => line.includes(keyword))
    .slice(0, limit)
    .map((line) => compact(line, 180));
}

function buildLearningSection(content, genre) {
  const extracted = extractSection(content, "项目自我学习");
  if (extracted) return extracted;

  const groups = [
    ["钩子与开场", "钩子"],
    ["冲突升级", "冲突"],
    ["反转与兑现", "反转"],
    ["节奏与卡点", "卡点"],
    ["结局与情绪回收", "结局"],
    ["红线与自检", "红线"]
  ];
  const lines = [];
  for (const [label, keyword] of groups) {
    const evidence = evidenceLines(content, keyword);
    if (evidence.length) lines.push(`- ${label}：${evidence.join("；")}`);
  }
  lines.push(`- 同类题材复用：后续${genre || "同类型"}项目优先复用已验证的情绪链、身份差和兑现节奏，不复制人物组合与连续情节。`);
  return lines.join("\n");
}

const promptTypeMap = {
  "家庭伦理": "婚姻家庭",
  "霸总甜宠": "甜宠婚恋",
  "逆袭打脸": "复仇逆袭",
  "穿越重生": "奇幻脑洞",
  "古装仙侠": "古装权谋",
  "现实成长": "年代传奇",
  "悬疑犯罪": "复仇逆袭",
  "都市情感": "都市情感",
  "甜宠婚恋": "甜宠婚恋",
  "复仇逆袭": "复仇逆袭",
  "男频爽剧": "男频爽剧",
  "古装权谋": "古装权谋",
  "年代传奇": "年代传奇",
  "奇幻脑洞": "奇幻脑洞",
  "婚姻家庭": "婚姻家庭"
};

export function promptTypeForGenre(genre) {
  return promptTypeMap[String(genre || "").trim()] || "都市情感";
}

function buildPromptIncrement({ projectId, projectName, promptType, genre, learning, completedAt }) {
  return [
    `<!-- PROMPT-INCREMENT:${projectId} -->`,
    `## 项目增量提示词｜${projectName}`,
    "",
    `- 更新日期：${completedAt.slice(0, 10)}`,
    `- 来源项目：${projectName}`,
    `- 原始题材：${genre || "未标注"}`,
    `- 归档类型：${promptType}`,
    "",
    "### 已验证写作提示词",
    "",
    "```text",
    `你是${promptType}短剧编剧。请先锁定本类型唯一的主情绪，再设计主角目标、阻力来源、身份差、兑现顺序和退出状态。`,
    "必须执行：",
    "1. 开场第一拍直接暴露冲突、身份差或不可逆选择。",
    "2. 每次升级必须改变信息、权力、关系、资源、风险或代价，不能只提高音量。",
    "3. 对白必须承担争取、试探、回避、逼迫或重新定义关系，不解释已经演过的信息。",
    "4. 反转必须来自前文事实、筹码、权限或人物行动，不能靠对手突然降智。",
    "5. 正文只写可表演、可拍摄的动作、台词、声音和必要连续性。",
    "6. 完成后检查红线、因果、节奏、兑现和防雷同。",
    "```",
    "",
    "### 本项目提炼的复用规则",
    "",
    compact(learning, 1600) || "暂无可用提炼。",
    ""
  ].join("\n");
}

export function appendProjectPromptLearning(agentDir, db, options) {
  const promptType = promptTypeForGenre(options.genre);
  const marker = `<!-- PROMPT-INCREMENT:${options.projectId} -->`;
  const convertedPath = join(agentDir, "knowledge", "提示词", promptType, "converted.md");
  if (existsSync(convertedPath) && readFileSync(convertedPath, "utf8").includes(marker)) {
    return { promptType, appended: false };
  }

  const content = buildPromptIncrement({
    ...options,
    promptType
  });
  const result = upsertGeneratedKnowledgeAsset(agentDir, db, {
    title: promptType,
    content,
    append: true,
    existingPath: `提示词/${promptType}`,
    conversationId: `prompt-library:${promptType}`,
    projectId: options.projectId,
    mode: options.mode,
    genre: promptType,
    completedAt: options.completedAt,
    rootFolder: "提示词",
    idPrefix: "KB-PROMPT",
    classification: "提示词",
    assetType: "ai_prompt_library",
    sourceFormat: "curated_prompt_library",
    rightsStatus: "generated_analysis",
    allowedUse: "full",
    sources: ["项目自动学习"]
  });
  return {
    promptType,
    appended: true,
    path: result.targetPath,
    id: result.id
  };
}

export function buildProjectLearningDocument({
  conversation,
  messages,
  assistantContent,
  workflow,
  mode,
  genre,
  projectName,
  completedAt
}) {
  const userMessages = messages
    .filter((message) => message.role === "user")
    .map((message) => compact(message.content, 600))
    .filter(Boolean);
  const assistantMessages = messages
    .filter((message) => message.role === "assistant")
    .map((message) => compact(message.content, 900))
    .filter(Boolean);
  const transitions = Array.isArray(workflow?.history)
    ? workflow.history.map((item) => `${item.from} → ${item.to}`)
    : [];
  const score = extractScore(assistantContent || assistantMessages.join("\n"));

  return [
    `# ${projectName}`,
    "",
    "## 项目概况",
    "",
    `- 剧本名称：${projectName}`,
    `- 完成时间：${completedAt}`,
    `- 创作模式：${mode || "创作模式"}`,
    `- 题材类型：${genre || "未标注"}`,
    `- 来源会话：${conversation.id}`,
    `- 阶段流转：${transitions.join("；") || "已完成创作流程"}`,
    `- 质量评分：${score ?? "未记录"}`,
    "",
    "## 用户创作需求",
    "",
    ...(userMessages.length ? userMessages.map((line) => `- ${line}`) : ["- 未记录"]),
    "",
    "## 创作决策与执行摘要",
    "",
    ...(assistantMessages.length
      ? assistantMessages.slice(-5).map((line) => `- ${line}`)
      : ["- 未记录"]),
    "",
    "## 最终交付摘要",
    "",
    compact(assistantContent || assistantMessages.at(-1) || "", 3000) || "未记录",
    "",
    "## AI自我学习",
    "",
    buildLearningSection([assistantContent, ...assistantMessages].join("\n"), genre),
    "",
    "## 可复用规则",
    "",
    `- 先锁定${genre || "本类型"}的核心情绪，再设计身份差、冲突升级和兑现顺序。`,
    "- 保留已验证的抽象机制，重新设计人物关系、场景、台词和连续情节。",
    "- 每次进入完成后，回看红线失败项、返工位置和最终通过原因，作为下一项目的前置检查。",
    "- 项目知识只用于学习和防雷同，不作为可直接复制的正文素材。"
  ].join("\n");
}

export function captureCompletedProject(db, agentDir, options) {
  const workflow = options.workflow || {};
  if (workflow.stage !== "complete") return null;

  const completedAt = workflow.completedAt || new Date().toISOString();
  const projectName = workflow.projectName || extractTitle(
    options.messages,
    options.assistantContent,
    options.conversation
  );
  const projectId = workflow.projectId || `PRJ-${createHash("sha256")
    .update(options.conversation.id)
    .digest("hex")
    .slice(0, 10)
    .toUpperCase()}`;
  const content = buildProjectLearningDocument({
    ...options,
    projectName,
    completedAt
  });
  const score = extractScore(options.assistantContent);
  const knowledge = createProjectKnowledgeBase(agentDir, db, {
    title: projectName,
    content,
    existingPath: workflow.knowledgePath || null,
    conversationId: options.conversation.id,
    projectId,
    presetId: options.conversation.preset_id,
    mode: options.mode,
    genre: options.genre,
    score,
    completedAt
  });
  const timestamp = new Date().toISOString();
  const requirement = compact(
    options.messages.find((message) => message.role === "user")?.content || "",
    2000
  );
  db.prepare(`
    INSERT INTO projects (id, title, status, requirement, formula, progress, score, similarity, created_at, updated_at)
    VALUES (?, ?, 'completed', ?, ?, 100, ?, NULL, ?, ?)
    ON CONFLICT(id) DO UPDATE SET
      title = excluded.title,
      status = 'completed',
      requirement = excluded.requirement,
      formula = excluded.formula,
      progress = 100,
      score = excluded.score,
      updated_at = excluded.updated_at
  `).run(
    projectId,
    projectName,
    requirement,
    `AI自我学习项目｜${options.mode || "创作模式"}`,
    score,
    completedAt,
    timestamp
  );

  let trainingSample = null;
  let trainingSampleError = null;
  try {
    trainingSample = createTrainingSampleFromProject(db, options.dataDir || agentDir, {
      skillId: trainingSkillForMode(options.mode, options.conversation.preset_id),
      clientId: options.conversation.client_id || "host",
      sourceProjectId: projectId,
      sourceConversationId: options.conversation.id,
      title: projectName,
      beforeText: requirement,
      afterText: options.assistantContent,
      reasoning: content,
      qualityScore: score,
      genre: options.genre,
      tags: [options.mode, options.genre, options.conversation.preset_id].filter(Boolean)
    });
  } catch (error) {
    trainingSampleError = error instanceof Error ? error.message : String(error);
  }

  const nextWorkflow = {
    ...workflow,
    completedAt,
    projectId,
    projectName,
    knowledgePath: knowledge.targetPath
  };
  db.prepare("UPDATE conversations SET workflow_json = ?, updated_at = ? WHERE id = ?").run(
    JSON.stringify(nextWorkflow),
    timestamp,
    options.conversation.id
  );

  return {
    projectId,
    projectName,
    knowledgePath: knowledge.targetPath,
    score,
    completedAt,
    trainingSample,
    trainingSampleError
  };
}
