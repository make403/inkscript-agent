export const knowledgeTaxonomy = [
  {
    name: "内容",
    keywords: ["剧本", "大纲", "分镜", "台词", "对白", "故事", "文章", "脚本", "初稿", "选集"]
  },
  {
    name: "知识",
    keywords: [
      "知识", "方法", "拆解", "趋势", "爆款", "题材", "榜单", "研究", "经验",
      "都市", "家庭伦理", "逆袭", "复仇", "悬疑", "穿越", "古装", "萌宝", "年代", "漫剧"
    ]
  },
  {
    name: "项目",
    keywords: ["项目", "需求", "方案", "进度", "世界观", "人物小传", "分集规划", "故事引擎", "设定卡"]
  },
  {
    name: "提示词",
    keywords: ["提示词", "prompt", "模板", "指令", "skill", "skills"]
  },
  {
    name: "归档",
    keywords: ["归档", "废弃", "历史版本", "过期"]
  }
];

export function ensureKnowledgeTaxonomy(root, mkdir) {
  for (const group of knowledgeTaxonomy) {
    mkdir(`${root}/${group.name}`, { recursive: true });
  }
}

export function classifyKnowledgeText(text) {
  const normalized = String(text || "").toLowerCase();
  let best = { path: "知识", score: 0 };

  for (const group of knowledgeTaxonomy) {
    if (group.name === "归档") continue;
    const score = group.keywords.reduce(
      (total, keyword) => total + (normalized.includes(keyword.toLowerCase()) ? 1 : 0),
      0
    );
    if (score > best.score) best = { path: group.name, score };
  }

  return best.path;
}
