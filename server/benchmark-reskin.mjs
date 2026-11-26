/*
 * 复刻模式把改动分成 A/B/C 三层：身份和专名必须换，普通台词可调，
 * 事件、人物关系和核心节拍不能动。这里的规则会被路由器、提示词和测试共用。
 */
export const benchmarkReskinVersion = "v1.0.0";

export const benchmarkChangeLevels = {
  A: {
    name: "A 级必改",
    items: [
      "人名，包括全名、简称、家族名、群演名和台词提及。",
      "称谓，包括职务称、亲缘称、江湖称、绰号和爱称。",
      "地名，包括城市、街道、小区、店铺、山川。",
      "机构名，包括公司、学校、医院、组织和帮派。",
      "道具名、品牌名、信物、文件和关键物品。",
      "称号、组织、信物等专有名词体系必须成套替换。",
      "口语表达、口头禅和客套语改写率不低于 70%。"
    ]
  },
  B: {
    name: "B 级可调",
    items: [
      "非金句普通对白可做 30%-50% 微调，信息量不得丢失。",
      "次要配角的性格细节和出场描写可调整，不得改变结构功能。",
      "场景陈设、天气和时段描写可调整，不得改变场景功能。",
      "时代和地域平移在本模式中默认不做。",
      "集数、场次数、场序和日/夜内/外一律不动。"
    ]
  },
  C: {
    name: "C 级禁改",
    items: [
      "主要事件和事件顺序不得增删挪移。",
      "名场面节拍和调度逻辑不得改变。",
      "人物关系结构和人物性格不得改变。",
      "核心反转、信息差和揭晓时机不得改变。",
      "金句只允许同功能重写，必须保留结构功能、爆点位置和力度。",
      "爽点间隔和情绪曲线不得改变。"
    ]
  }
};

export const benchmarkSelfChecks = [
  "原作人名、简称、绰号、机构名全稿残留为 0。",
  "亲属同姓，非亲属主要角色不撞姓、不撞音。",
  "称谓四类全部建表并做全文搜索。",
  "场景名、地名、机构名已完成大改，真实机构改为虚构机构。",
  "道具按自由换、同功能替换、禁换三档处理并有记录。",
  "专有名词体系成套重造，不与已知 IP 冲突。",
  "口语层改写率不低于 70%。",
  "非金句对白改动率在 30%-50%，信息量不丢失。",
  "金句完成同功能重写，爆点位置与力度保持。",
  "动作行只替换专名，不修改动作写法。",
  "场次与阶段一一对应，无增场、缺场和挪场。",
  "人物行、集号和场头数量与阶段一一致。",
  "前后场道具、称呼和指代衔接无断裂。",
  "正文无标红、无高光钩子卡点等标记。",
  "所有改动均有映射记录，可追溯、可复核。",
  "用户要求全量对话改写时，逐句对白不得保留原句，禁止只替换专名或虚词后沿用原结构。",
  "每一集必须有明确集号，不得省略“第X集”。",
  "每一场必须有“场号 时间 内/外 地点”场头，紧跟“人物：”行，再进行动作和对白。",
  "长剧本必须持续输出到本批结束，不得因单次输出上限停在中途。",
  "新剧名去掉书名号后不得超过 20 个字符，标点计入，超长必须改短。",
  "同一套衣服全稿只使用一个叫法，不得同装异名；换衣服时在新场次写清新叫法。"
];

const authorizationTerms = [
  "已获授权",
  "有授权",
  "自有版权",
  "自有剧本",
  "原创剧本",
  "公司版权",
  "版权归我方",
  "买断版权"
];

const reskinTerms = [
  "换皮",
  "洗稿",
  "换人名",
  "换名字",
  "改名",
  "降重",
  "复刻剧本",
  "完整改写",
  "根据原剧本重写"
];

const dialogueRewriteTerms = [
  "中译中",
  "全部对话",
  "所有对话",
  "每句都改",
  "每句话都要改",
  "对话都要更改",
  "不能照搬",
  "不要原文",
  "更改力度大"
];

const officialRepairReskinTerms = [
  "阶段一＋阶段二",
  "阶段一+阶段二",
  "阶段一阶段二",
  "修复＋换皮",
  "修复+换皮",
  "修复换皮",
  "换皮＋修复",
  "换皮+修复",
  "换皮修复"
];

const directCopyTerms = ["原文照抄", "逐字保留", "一字不改", "直接复制", "照搬原文", "保留原台词"];

export function evaluateBenchmarkPolicy(content) {
  const text = String(content || "");
  const authorized = authorizationTerms.some((term) => text.includes(term));
  const reskinRequested = reskinTerms.some((term) => text.includes(term));
  const explicitDialogueRewriteRequested = dialogueRewriteTerms.some((term) => text.includes(term));
  const officialWorkflowRequested = officialRepairReskinTerms.some((term) => (
    text.replace(/\s+/g, "").replace(/\+/g, "＋").includes(term.replace(/\s+/g, ""))
  ));
  const dialogueRewriteRequested = explicitDialogueRewriteRequested || officialWorkflowRequested;
  const directCopy = directCopyTerms.some((term) => text.includes(term));
  return {
    authorized,
    reskinRequested,
    dialogueRewriteRequested,
    officialWorkflowRequested,
    directCopy,
    allowedMode: directCopy
      ? "analysis_only"
      : reskinRequested && !authorized && !officialWorkflowRequested
        ? "analysis_only"
        : reskinRequested || officialWorkflowRequested
          ? "reskin"
          : "analysis",
    warnings: [
      ...(directCopy ? ["禁止保留或照搬原台词，只能做机制分析和同功能重写。"] : []),
      ...(reskinRequested && !authorized && !officialWorkflowRequested
        ? ["未确认授权前只做机制拆解，不执行完整换皮。"]
        : [])
    ]
  };
}

export function buildBenchmarkPrompt(policy = {}) {
  const levels = Object.entries(benchmarkChangeLevels).flatMap(([level, item]) => [
    `${level}｜${item.name}`,
    ...item.items.map((rule) => `- ${rule}`)
  ]);
  return [
    `复刻换皮标准：${benchmarkReskinVersion}`,
    "总原则：骨架一根不动，表皮全部换新；改语言不改事件，改细节不改节拍。",
    policy.officialWorkflowRequested
      ? "首选执行 Skill：short-drama-repair-reskin（v1.0.0）。用户使用“阶段一＋阶段二”或“修复＋换皮”时，必须按该 Skill 一步跑到底，不逐阶段确认。"
      : "优先使用 short-drama-repair-reskin；只有该 Skill 无法覆盖当前任务时才使用通用对标规则。",
    policy.dialogueRewriteRequested
      ? "本轮用户明确要求全量对话改写：逐句对白必须与原文不同，不能只换人名、不能只加语气词、不能保留原句骨架。金句只允许保留位置和力度，也必须重写。"
      : "对白至少完成同功能重写，不得把原文对白原样带入。",
    "禁止摘要化和压缩：原文每一集、每一场、每一个人物行都必须有对应交付；不得合并场景、删减事件、跳过转场或只输出节选。",
    "长稿必须通过 write_output_file 分批追加，直到原文全部场次和台词完成；不能用“内容较多”“省略若干场”等占位句代替正文。",
    "",
    "剧本输出格式硬约束：",
    "- 剧名去掉书名号后不得超过 20 个字符（标点计入），这是后台提审硬限制。",
    "- 同一套衣服全稿只用一个叫法，不得出现同装异名；换衣服时在新场次写清新叫法。",
    "- 每集开头必须单独写“第X集”。",
    "- 每场必须写“场号 时间 内/外 地点”，例如“1-1 日 内 客厅”。",
    "- 场头下一行必须写“人物：角色1、角色2”，再进行动作和对白。",
    "- 批量输出时必须写完整集，不得停在半集或半句话。",
    "- 输出达到长度上限时，下一步必须从断点继续，不重复已经输出内容。",
    ...levels,
    "",
    "授权与使用边界：",
    `- 当前模式：${policy.allowedMode || "analysis"}`,
    `- 授权状态：${policy.authorized ? "已确认授权" : "未确认授权"}`,
    "- 未确认授权时不得逐字复制、保留原台词或输出可替代原作的完整表达。",
    "",
    "强制交付结构：",
    "1. 原作机制拆解表。",
    "2. A/B/C 边界判断。",
    "3. 剧名、人名、称谓、场景、机构、道具和专有体系映射表。",
    "4. 语域档位和语言层改写记录。",
    "5. 阶段一正式成果：`《剧名》XX集-中文口语化规整稿.docx` + `《剧名》XX集-整理报告.md`。",
    "6. 阶段二正式成果：`《新剧名》XX集-换皮版.docx` + `《新剧名》XX集-换皮对照表.md`。",
    `7. ${benchmarkSelfChecks.length} 项骨架与残留校验报告。`,
    "最终交付压缩包只包含以上四份正式成果；`.txt`、脚本、rules.json 和中间文件不入包。",
    "以上文件必须实际生成；不能在聊天里声称“已导出”但没有对应文件。",
    "",
    `${benchmarkSelfChecks.length} 项严格自检：`,
    ...benchmarkSelfChecks.map((item, index) => `${index + 1}. ${item}`)
  ].join("\n");
}
