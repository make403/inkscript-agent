import { mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { importKnowledgeFiles } from "./knowledge-service.mjs";
import { classifyKnowledgeText } from "./knowledge-taxonomy.mjs";

const hookSignals = [
  "后悔", "打脸", "复仇", "反转", "隐藏身份", "马甲", "穿越", "重生", "系统",
  "闪婚", "离婚", "追妻", "婆媳", "豪门", "真假千金", "萌宝", "悬疑", "逆袭",
  "战神", "赘婿", "读心", "先婚后爱", "家庭伦理", "身份错位", "信息差", "强冲突",
  "连续反转", "甜宠", "虐恋", "复仇清算", "女性成长", "亲情", "打脸爽感"
];

const mechanismCatalog = [
  {
    id: "identity",
    label: "身份错位",
    terms: ["隐藏身份", "马甲", "战神", "赘婿", "真假千金", "身份错位", "重生", "穿越"],
    analysis: "先用低谷身份制造轻视，再把真实身份留作中段或结尾释放，形成持续的信息差。"
  },
  {
    id: "revenge",
    label: "复仇清算",
    terms: ["复仇", "清算", "背叛", "前夫", "前妻", "后悔", "反击", "制裁"],
    analysis: "受害关系先建立，反派不断升级压迫，主角每次反制都改变力量关系和结局代价。"
  },
  {
    id: "face",
    label: "打脸爽感",
    terms: ["打脸", "逆袭", "豪门", "神豪", "神医", "学霸", "碾压", "看不起"],
    analysis: "先让主角被低估，再在公开场合用事实完成反驳，适合短周期兑现并制造传播片段。"
  },
  {
    id: "family",
    label: "家庭伦理冲突",
    terms: ["婆媳", "婚姻", "家庭", "亲家", "继承", "原生家庭", "亲子", "家长"],
    analysis: "矛盾发生在无法轻易退出的亲密关系里，人物选择和家庭利益会持续放大压力。"
  },
  {
    id: "baby",
    label: "萌宝/亲情钩子",
    terms: ["萌宝", "亲子", "孩子", "带球跑", "读心", "寻亲", "认亲", "团宠"],
    analysis: "用孩子的纯真或特殊能力降低理解门槛，同时把成年人的秘密和亲情缺口绑在一起。"
  },
  {
    id: "mystery",
    label: "悬念信息差",
    terms: ["悬疑", "真相", "误会", "命案", "秘密", "证据", "反转", "没想到", "原来"],
    analysis: "先提出一个未解问题，再通过证据、误认和关系变化分批释放信息，维持追看动力。"
  },
  {
    id: "romance",
    label: "情感关系推进",
    terms: ["闪婚", "先婚后爱", "甜宠", "追妻", "离婚", "虐恋", "熟龄", "心动"],
    analysis: "关系承诺与个人目标互相拉扯，每次靠近都伴随新的误会、边界或现实代价。"
  },
  {
    id: "system",
    label: "系统/规则型设定",
    terms: ["系统", "穿越", "重生", "穿书", "快穿", "末世", "金手指"],
    analysis: "把抽象目标变成可见规则和即时反馈，主角必须在规则限制下做出连续选择。"
  }
];

function safeTitle(value, index) {
  return String(value || `榜单作品-${index + 1}`)
    .replace(/[<>:"/\\|?*\u0000-\u001f]/g, "-")
    .slice(0, 80);
}

function detectSignals(text) {
  const normalized = String(text || "").toLowerCase();
  return hookSignals.filter((signal) => normalized.includes(signal.toLowerCase()));
}

function detectMechanisms(text) {
  const normalized = String(text || "").toLowerCase();
  return mechanismCatalog
    .map((mechanism) => ({
      ...mechanism,
      score: mechanism.terms.reduce(
        (score, term) => score + (normalized.includes(term.toLowerCase()) ? 1 : 0),
        0
      )
    }))
    .filter((mechanism) => mechanism.score > 0)
    .sort((a, b) => b.score - a.score)
    .slice(0, 4);
}

function chineseNumber(value) {
  const map = { 一: 1, 二: 2, 三: 3, 四: 4, 五: 5, 六: 6, 七: 7, 八: 8, 九: 9, 十: 10 };
  if (/^\d+$/.test(value)) return Number(value);
  if (value === "十") return 10;
  if (value.startsWith("十")) return 10 + (map[value[1]] || 0);
  if (value.includes("十")) {
    const [left, right] = value.split("十");
    return (map[left] || 1) * 10 + (map[right] || 0);
  }
  return map[value] || 0;
}

function extractScriptInsights(text) {
  const source = String(text || "");
  const episodeMatches = [...source.matchAll(/第\s*([0-9一二三四五六七八九十百]+)\s*集/g)];
  const episodeNumbers = episodeMatches.map((match) => chineseNumber(match[1])).filter(Boolean);
  const sceneCount = (source.match(/(?:^|\n)\s*(?:\d+-\d+|第[^\n]{1,8}场)\s/g) || []).length;
  const speakerCounts = new Map();
  for (const match of source.matchAll(/(?:^|\n)\s*([\u4e00-\u9fa5A-Za-z·]{2,8})(?:（[^）]*）)?\s*[：:]/g)) {
    const name = match[1].trim();
    if (["人物", "场景", "地点", "时间", "字幕", "画面"].includes(name)) continue;
    speakerCounts.set(name, (speakerCounts.get(name) || 0) + 1);
  }
  const characters = [...speakerCounts.entries()]
    .sort((a, b) => b[1] - a[1])
    .slice(0, 15)
    .map(([name, count]) => ({ name, count }));
  const dialogueLines = source.split(/\r?\n/).filter((line) => /^[^：:\n]{2,10}[：:]/.test(line.trim())).length;
  const reversalSignals = ["反转", "竟然", "没想到", "原来", "真相", "揭穿", "发现", "误会"];
  const reversals = reversalSignals.filter((word) => source.includes(word));
  return {
    episodeCount: episodeNumbers.length ? Math.max(...episodeNumbers) : 0,
    sceneCount,
    dialogueLines,
    characters,
    reversals
  };
}

function firstMeaningfulSentence(text) {
  const normalized = String(text || "").replace(/\s+/g, " ").trim();
  if (!normalized) return "";
  const sentence = normalized.split(/(?<=[。！？!?])/).find((part) => part.trim().length >= 12);
  return (sentence || normalized).slice(0, 180);
}

function buildHookAnalysis(title, summary, mechanisms) {
  const text = `${title} ${summary}`;
  if (/隐藏身份|马甲|战神|赘婿/.test(text)) {
    return "先制造被轻视的弱者位置，再埋入真实身份，利用“何时揭晓、谁会后悔”维持追看。";
  }
  if (/后悔|打脸|复仇|背叛|前夫|前妻/.test(text)) {
    return "用关系背叛建立情绪债，再让主角通过连续反制兑现观众期待。";
  }
  if (/萌宝|孩子|亲子|读心|团宠/.test(text)) {
    return "用孩子的行动或特殊能力快速建立关系，把亲情缺口变成每集的情感回报。";
  }
  if (/悬疑|真相|命案|秘密|证据/.test(text)) {
    return "先抛出一个无法忽略的问题，再通过证据和误认分批释放信息。";
  }
  const lead = firstMeaningfulSentence(summary);
  if (lead) return `从公开简介看，开场信息集中在“${lead}”这一关系或利益冲突上。`;
  return mechanisms[0]?.analysis || "当前公开信息不足，暂无法确认具体开场钩子。";
}

function buildAudience(classification) {
  if (classification.includes("家庭") || classification.includes("都市")) return "偏家庭关系、婚恋和女性情绪议题受众";
  if (classification.includes("逆袭") || classification.includes("复仇")) return "偏爽感、身份反差和情绪兑现受众";
  if (classification.includes("萌宝")) return "偏亲子、家庭陪伴和轻爽感受众";
  if (classification.includes("悬疑")) return "偏悬念、强情节和信息差受众";
  if (classification.includes("古装")) return "偏古装、权谋、情感与女频受众";
  if (classification.includes("年代")) return "偏年代记忆、现实奋斗与家庭受众";
  return "以短剧核心用户为主，具体受众需结合平台数据复核";
}

function markdownLink(url) {
  const value = String(url || "").trim();
  if (!value) return "未提供";
  return `[查看来源](${value.replace(/\)/g, "%29")})`;
}

export async function analyzePlatformItems(baseDir, db, options) {
  const items = Array.isArray(options.items) ? options.items : [];
  if (!items.length) return { imported: [] };

  const tempDir = mkdtempSync(join(tmpdir(), "inkScript-learning-"));
  const paths = [];
  try {
    const platform = String(options.platform || "其他平台").replace(/[<>:"/\\|?*]/g, "-");
    for (let index = 0; index < items.length; index += 1) {
      const item = items[index] || {};
      const title = item.title || item.name || item.workTitle || `榜单作品-${index + 1}`;
      const summary = item.summary || item.description || item.desc || item.intro || "";
      const metrics = item.metrics || item.score || item.heat || item.rank || "";
      const fullText = item.fullText || item.script || item.content || "";
      const sourceUrl = item.url || item.sourceUrl || "";
      const text = `${title}\n${summary}\n${JSON.stringify(metrics)}\n${fullText}`;
      const signals = detectSignals(text);
      const mechanisms = detectMechanisms(text);
      const classification = classifyKnowledgeText(text);
      const insights = extractScriptInsights(fullText || summary);
      const document = [
        "# 爆款短剧分析卡",
        "",
        "## 来源与版权",
        "",
        `- 平台或发现渠道：${platform}`,
        `- 作品或文章：${title}`,
        `- 来源链接：${markdownLink(sourceUrl)}`,
        `- 榜单/热度数据：${typeof metrics === "string" ? metrics || "未提供" : JSON.stringify(metrics)}`,
        "- 说明：本卡只保存结构化分析与公开摘要，不保存未经授权的完整剧本和逐句对白。",
        "",
        "## 自动判断",
        "",
        `- 题材分类：${classification}`,
        `- 目标受众：${buildAudience(classification)}`,
        `- 检测到的爆款信号：${signals.length ? signals.join("、") : "暂无明确信号"}`,
        `- 识别集数：${insights.episodeCount || "未提供完整剧本"}`,
        `- 识别场次：${insights.sceneCount || "未提供完整剧本"}`,
        `- 对白行数：${insights.dialogueLines || "未提供完整剧本"}`,
        "",
        "## 公开简介",
        "",
        summary || "未返回公开简介，仅保留来源信息。",
        "",
        "## 爆款原因拆解",
        "",
        `- 开场钩子：${buildHookAnalysis(title, summary, mechanisms)}`,
        `- 核心机制：${mechanisms.length ? mechanisms.map((mechanism) => mechanism.label).join("、") : "公开信息不足，待补充榜单数据或剧情简介"}`,
        `- 情绪驱动：${signals.length ? signals.slice(0, 8).join("、") : "未检测到明确强情绪信号"}`,
        `- 留存逻辑：${mechanisms[0]?.analysis || "建议结合平台前 3 秒、前 3 集留存数据继续验证。"}`,
        "",
        "## 剧本结构理解",
        "",
        insights.characters.length
          ? `- 高频角色：${insights.characters.map((item) => `${item.name}(${item.count})`).join("、")}`
          : "- 高频角色：缺少完整对白，暂不能形成角色频次。",
        insights.reversals.length
          ? `- 反转相关表达：${insights.reversals.join("、")}`
          : "- 反转相关表达：未检测到明显反转关键词。",
        "",
        "## 可迁移写作公式",
        "",
        "1. 前三秒先给出身份落点、关系冲突或异常事件。",
        "2. 让主角每一次行动都改变力量关系，而不只是重复受气。",
        "3. 每 1 到 2 集给出一次小回报，每 3 到 5 集兑现一次关系或身份反转。",
        "4. 替换主角职业、反派动机、反转装置和结局代价，保留情绪机制，不复制原剧情。",
        "",
        "## 不可复制清单",
        "",
        "- 不复制原作品台词、独有表达、人物组合和连续情节。",
        "- 不把平台文章、榜单摘要或他人剧本直接作为生成正文的引用。",
        "- 只迁移抽象机制，并在新项目中重新设计人物、冲突和结局。"
      ].join("\n");
      const filePath = join(tempDir, `${safeTitle(title, index)}.md`);
      writeFileSync(filePath, document, "utf8");
      paths.push(filePath);
    }

    const results = await importKnowledgeFiles(baseDir, db, {
      paths,
      targetPath: "知识",
      rightsStatus: "generated_analysis",
      allowedUse: "full"
    });
    return { imported: results };
  } finally {
    rmSync(tempDir, { recursive: true, force: true, maxRetries: 5, retryDelay: 50 });
  }
}
