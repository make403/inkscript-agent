import {
  creationRedlineSummary,
  evaluateCreationRedline
} from "./creation-redlines.mjs";
import {
  buildWorkflowPrompt,
  isWorkflowConfirmation,
  parseWorkflowState
} from "./creation-workflow.mjs";
import {
  buildBenchmarkPrompt,
  evaluateBenchmarkPolicy
} from "./benchmark-reskin.mjs";
import {
  manualModeTaxonomy,
  manualModeTaxonomyVersion
} from "./manual-mode-taxonomy.mjs";

/*
 * 路由层只决定“本轮该走哪个预设、带哪些 Skill、是否推进工作流”。
 * 具体内容仍交给主进程调用模型完成，避免在 HTTP 路由里复制一套写作逻辑。
 */
const mandatoryScriptRuleSkillId = "script-generation-rules";
const benchmarkPrimarySkillId = "short-drama-repair-reskin";

const creationDefaultSkills = [
  mandatoryScriptRuleSkillId,
  "requirement-interview",
  "genre-detection",
  "creative-selection",
  "creation-redline-check"
];

const overseasCreationDefaultSkills = [
  mandatoryScriptRuleSkillId,
  "requirement-interview",
  "genre-detection",
  "creative-selection",
  "creation-redline-global",
  "cultural-localization",
  "market-format-adaptation"
];

const benchmarkDefaultSkills = [
  benchmarkPrimarySkillId,
  "benchmark-analysis",
  "benchmark-reskin",
  "requirement-interview",
  "creative-selection"
];

const benchmarkQuestionSet = [
  "复刻原稿的版权状态是什么？自有、已授权、公版，还是仅用于机制分析？",
  "本轮只做机制拆解，还是已经确认授权并执行完整换皮？",
  "是否锁定原作集数、场次数、场序、日/夜和内/外？",
  "新剧名、人名、称谓、场景、机构、道具和专有名词体系有哪些必须遵守的要求？",
  "目标题材、平台、受众和语言语域档位是什么？",
  "允许改写的语言层范围是什么？口语、普通对白和金句分别如何处理？",
  "哪些元素必须保留，哪些旧专名必须做到全文零残留？"
];

const formPresetIds = new Set([
  "form-creation-mode",
  "form-overseas-creation-mode"
]);
const iterationPresetIds = new Set(["iteration-mode"]);
const formSubmissionMarker = "【创作参数表单】";
const formStartCommands = new Set([
  "开始创作",
  "开始",
  "打开表单",
  "手动创作",
  "开始手动创作"
]);

const benchmarkOneShotCommands = new Set([
  "阶段一＋阶段二",
  "阶段一阶段二",
  "修复＋换皮",
  "修复换皮",
  "换皮＋修复",
  "换皮修复"
]);

function isBenchmarkOneShot(content) {
  const text = normalize(content).replace(/\+/g, "＋");
  return [...benchmarkOneShotCommands].some((command) => (
    text === command || text.startsWith(`${command}，`) || text.startsWith(`${command},`)
  ));
}

function isBenchmarkScriptAttachment(attachmentInfo = [], content = "") {
  const text = normalize(content);
  if (/仅分析|只分析|不要换皮|先拆解|只拆解/.test(text)) return false;
  return attachmentInfo.some((item) => /\.(txt|docx?|md)$/i.test(String(item?.name || item?.path || "")));
}

function boardOptions(boardTitle, predicate = () => true) {
  return (manualModeTaxonomy[boardTitle] || [])
    .filter(predicate)
    .map((item) => `${item.code || item.id}｜${item.label}`);
}

function optionByCode(options, code) {
  return options.find((option) => option.startsWith(`${code}｜`)) || options[0] || "";
}

function optionsByCodes(options, codes) {
  return codes
    .map((code) => optionByCode(options, code))
    .filter(Boolean);
}

const manualOptions = {
  platforms: boardOptions("B 平台与变现", (item) => item.code.startsWith("平台·")),
  monetization: boardOptions("B 平台与变现", (item) => item.code.startsWith("变现·")),
  productionForms: boardOptions("C 形态与集数", (item) => item.code.startsWith("形态·")),
  episodeBands: boardOptions("C 形态与集数", (item) => item.code.startsWith("集数·")),
  audiences: boardOptions("D 受众"),
  motifs: boardOptions("E 情绪母题 M"),
  emotions: boardOptions("F 底层情绪 EF"),
  engines: boardOptions("G 情绪引擎 NM"),
  engineSubtypes: boardOptions("H 引擎子类型"),
  themeAxes: boardOptions("I 题材轴 TX"),
  themeFamilies: boardOptions("J 题材族 TZ"),
  formulas: boardOptions("R 黄金配方 R"),
  conflicts: boardOptions("K 冲突对象 CR"),
  relationships: boardOptions("L 人物关系位 RL"),
  settings: boardOptions("M 设定层 ST"),
  endings: boardOptions("N 结局 END"),
  painPoints: boardOptions("S 中老年痛点 PF"),
  hooks: boardOptions("O 集尾钩子 H"),
  bridges: boardOptions("P 桥段 B"),
  rhythms: boardOptions(
    "S3 卡段节奏型 RT-x",
    (item) => item.code.startsWith("RT-")
  ),
  differentiation: boardOptions("Q 差异化变量槽 VS"),
  trafficPoints: boardOptions("T 投流素材点 MS"),
  beats: boardOptions("U 竖屏节拍 BT"),
  cardPointTypes: boardOptions(
    "O2 卡点类型 QT",
    (item) => item.code.startsWith("QT")
  ),
  faceSlapMethods: boardOptions(
    "P2 打脸手段 PK",
    (item) => item.code.startsWith("PK")
  ),
  deliveryRules: boardOptions("W 节奏与交付确认"),
  references: boardOptions("X 对标剧库（139）")
};

const manualCoreFields = [
  {
    id: "motif",
    section: "故事内核",
    label: "情绪母题 M",
    type: "select",
    required: true,
    defaultValue: manualOptions.motifs[0],
    options: manualOptions.motifs
  },
  {
    id: "baseEmotion",
    section: "故事内核",
    label: "底层情绪 EF",
    type: "select",
    required: true,
    defaultValue: manualOptions.emotions[0],
    options: manualOptions.emotions
  },
  {
    id: "engine",
    section: "故事内核",
    label: "情绪引擎 NM",
    type: "select",
    required: true,
    defaultValue: manualOptions.engines[0],
    options: manualOptions.engines
  },
  {
    id: "engineSubtype",
    section: "故事内核",
    label: "引擎子类型",
    type: "select",
    required: true,
    defaultValue: manualOptions.engineSubtypes[0],
    options: manualOptions.engineSubtypes
  },
  {
    id: "themeAxis",
    section: "故事内核",
    label: "题材轴 TX",
    type: "select",
    required: true,
    defaultValue: manualOptions.themeAxes[0],
    options: manualOptions.themeAxes
  },
  {
    id: "themeFamily",
    section: "故事内核",
    label: "题材族 TZ",
    type: "select",
    required: false,
    defaultValue: manualOptions.themeFamilies[0],
    options: manualOptions.themeFamilies
  },
  {
    id: "formula",
    section: "故事内核",
    label: "黄金配方 R",
    type: "select",
    required: false,
    defaultValue: [],
    options: manualOptions.formulas
  },
  {
    id: "conflict",
    section: "冲突人设",
    label: "冲突对象 CR",
    type: "select",
    required: true,
    defaultValue: manualOptions.conflicts[0],
    options: manualOptions.conflicts
  },
  {
    id: "relationship",
    section: "冲突人设",
    label: "主要人物关系位 RL",
    type: "select",
    required: true,
    defaultValue: manualOptions.relationships[0],
    options: manualOptions.relationships
  },
  {
    id: "specialSettings",
    section: "冲突人设",
    label: "特殊设定 ST",
    type: "multi",
    required: false,
    defaultValue: [],
    options: manualOptions.settings
  },
  {
    id: "ending",
    section: "冲突人设",
    label: "结局 END",
    type: "select",
    required: true,
    defaultValue: manualOptions.endings[0],
    options: manualOptions.endings
  },
  {
    id: "painPoints",
    section: "冲突人设",
    label: "中老年痛点 PF",
    type: "multi",
    required: false,
    defaultValue: [],
    options: manualOptions.painPoints
  },
  {
    id: "heroWho",
    section: "主角三件套",
    label: "主角是谁",
    type: "text",
    required: true,
    defaultValue: ""
  },
  {
    id: "heroWant",
    section: "主角三件套",
    label: "主角要什么",
    type: "text",
    required: true,
    defaultValue: ""
  },
  {
    id: "heroBlocker",
    section: "主角三件套",
    label: "被谁阻挡",
    type: "text",
    required: true,
    defaultValue: ""
  },
  {
    id: "heroStakes",
    section: "主角三件套",
    label: "失败赌注",
    type: "text",
    required: true,
    defaultValue: ""
  },
  {
    id: "hookCount",
    section: "执行交付",
    label: "钩子数量",
    type: "number",
    required: false,
    min: 3,
    max: 30,
    defaultValue: 8
  },
  {
    id: "reversalCount",
    section: "执行交付",
    label: "反转数量",
    type: "number",
    required: false,
    min: 0,
    max: 30,
    defaultValue: 5
  },
  {
    id: "primaryHook",
    section: "执行交付",
    label: "主集尾钩子 H",
    type: "select",
    required: true,
    defaultValue: manualOptions.hooks[0],
    options: manualOptions.hooks
  },
  {
    id: "mainBridge",
    section: "执行交付",
    label: "主桥段 B",
    type: "select",
    required: true,
    defaultValue: manualOptions.bridges[0],
    options: manualOptions.bridges
  },
  {
    id: "differentiation1",
    section: "执行交付",
    label: "差异化变量 1",
    type: "select",
    required: false,
    defaultValue: manualOptions.differentiation[0],
    options: manualOptions.differentiation
  },
  {
    id: "differentiation2",
    section: "执行交付",
    label: "差异化变量 2",
    type: "select",
    required: false,
    defaultValue: manualOptions.differentiation[1] || manualOptions.differentiation[0],
    options: manualOptions.differentiation
  },
  {
    id: "trafficPoint",
    section: "执行交付",
    label: "主投流素材点 MS",
    type: "select",
    required: false,
    defaultValue: manualOptions.trafficPoints[0],
    options: manualOptions.trafficPoints
  },
  {
    id: "beat",
    section: "执行交付",
    label: "竖屏节拍 BT",
    type: "select",
    required: false,
    defaultValue: manualOptions.beats[0],
    options: manualOptions.beats
  },
  {
    id: "rhythmType",
    section: "执行交付",
    label: "卡段节奏型 RT",
    type: "select",
    required: true,
    defaultValue: optionByCode(manualOptions.rhythms, "RT-A"),
    options: manualOptions.rhythms
  },
  {
    id: "cardPointTypes",
    section: "执行交付",
    label: "卡点类型 QT",
    type: "multi",
    required: true,
    defaultValue: optionsByCodes(manualOptions.cardPointTypes, ["QT1", "QT2", "QT3", "QT4", "QT5", "QT6"]),
    options: manualOptions.cardPointTypes
  },
  {
    id: "faceSlapMethods",
    section: "执行交付",
    label: "打脸手段 PK",
    type: "multi",
    required: false,
    defaultValue: optionsByCodes(manualOptions.faceSlapMethods, ["PK1", "PK2", "PK3", "PK4", "PK5"]),
    options: manualOptions.faceSlapMethods
  },
  {
    id: "deliveryRules",
    section: "执行交付",
    label: "交付与检查点",
    type: "multi",
    required: false,
    defaultValue: [],
    options: manualOptions.deliveryRules
  },
  {
    id: "reference",
    section: "对标参考",
    label: "对标样本（可选）",
    type: "select",
    required: false,
    defaultValue: manualOptions.references[0],
    options: manualOptions.references
  }
];

function makeManualFormSpec(spec) {
  return {
    ...spec,
    fields: (spec.fields || []).map((field) => {
      if (field.type !== "select") return field;
      const defaultValue = Array.isArray(field.defaultValue)
        ? field.defaultValue
        : field.defaultValue == null || field.defaultValue === ""
          ? []
          : [field.defaultValue];
      return {
        ...field,
        type: "multi",
        defaultValue
      };
    })
  };
}

const domesticFormSpec = makeManualFormSpec({
  id: "domestic-creation-form",
  version: manualModeTaxonomyVersion,
  title: "国内创作参数",
  description: `按立项思维导图 ${manualModeTaxonomyVersion} 选择平台、形态、情绪引擎、题材、人设、冲突和执行交付参数。`,
  fields: [
    {
      id: "platform",
      section: "立项底座",
      label: "目标平台",
      type: "select",
      required: true,
      defaultValue: optionByCode(manualOptions.platforms, "平台·视频号"),
      options: manualOptions.platforms
    },
    {
      id: "paymentMode",
      section: "立项底座",
      label: "变现方式",
      type: "select",
      required: true,
      defaultValue: [
        optionByCode(manualOptions.monetization, "变现·小程序付费"),
        optionByCode(manualOptions.monetization, "变现·广告免费")
      ],
      options: manualOptions.monetization
    },
    {
      id: "productionForm",
      section: "立项底座",
      label: "制作形态",
      type: "select",
      required: true,
      defaultValue: optionByCode(manualOptions.productionForms, "形态·仿真人剧"),
      options: manualOptions.productionForms
    },
    {
      id: "episodeBand",
      section: "立项底座",
      label: "集数档位",
      type: "select",
      required: true,
      defaultValue: optionByCode(manualOptions.episodeBands, "集数·60–79"),
      options: manualOptions.episodeBands
    },
    {
      id: "episodeCount",
      section: "立项底座",
      label: "具体集数",
      type: "number",
      required: true,
      min: 20,
      max: 300,
      defaultValue: 70
    },
    {
      id: "audience",
      section: "立项底座",
      label: "目标受众",
      type: "select",
      required: true,
      defaultValue: optionByCode(manualOptions.audiences, "★ 70 后女性（主受众）"),
      options: manualOptions.audiences
    },
    ...manualCoreFields
  ]
});

const overseasFormSpec = makeManualFormSpec({
  id: "overseas-creation-form",
  title: "海外创作参数",
  description: "填写目标市场、语言、分级，并按立项思维导图选择情绪引擎、题材、人设、冲突和执行参数。",
  fields: [
    {
      id: "marketRegion",
      section: "海外底座",
      label: "目标国家或地区",
      type: "text",
      required: true,
      defaultValue: "美国"
    },
    {
      id: "language",
      section: "海外底座",
      label: "语言",
      type: "select",
      required: true,
      defaultValue: "英语",
      options: ["英语", "西班牙语", "葡萄牙语", "日语", "韩语", "阿拉伯语", "其他"]
    },
    {
      id: "platform",
      section: "海外底座",
      label: "发布平台",
      type: "text",
      required: true,
      defaultValue: "TikTok"
    },
    {
      id: "contentRating",
      section: "海外底座",
      label: "内容分级",
      type: "select",
      required: true,
      defaultValue: "16+",
      options: ["全年龄", "13+", "16+", "18+"]
    },
    {
      id: "audience",
      section: "海外底座",
      label: "目标受众",
      type: "select",
      required: true,
      defaultValue: manualOptions.audiences[0],
      options: manualOptions.audiences
    },
    ...manualCoreFields,
    {
      id: "localization",
      section: "海外底座",
      label: "本地化要求",
      type: "multi",
      required: false,
      defaultValue: [],
      options: ["姓名", "称谓", "节日", "饮食", "职场", "法律", "宗教", "日常生活"]
    }
  ]
});

function parseJson(value, fallback) {
  try {
    return JSON.parse(value);
  } catch {
    return fallback;
  }
}

function normalize(value) {
  return String(value || "").toLowerCase().replace(/\s+/g, "");
}

const creativeIntentKeywords = [
  "短剧", "剧本", "故事", "题材", "大纲", "分集", "人物", "角色", "剧情",
  "钩子", "反转", "冲突", "结局", "对白", "台词", "分镜", "编剧", "改写",
  "重写", "续写", "对标", "创作", "爆款", "爽点", "卡点"
];

function directGeneralReply(content) {
  const text = normalize(content);
  if (/(北京时间|现在是.*几点|现在.*时间|几点)/.test(text)) {
    const formatted = new Intl.DateTimeFormat("zh-CN", {
      timeZone: "Asia/Shanghai",
      year: "numeric",
      month: "2-digit",
      day: "2-digit",
      hour: "2-digit",
      minute: "2-digit",
      second: "2-digit",
      hour12: false
    }).format(new Date());
    return `现在是北京时间 ${formatted}。`;
  }
  return null;
}

function hasCreativeIntent(content, attachmentInfo, conversation) {
  if (attachmentInfo.length > 0) return true;
  const text = normalize(content);
  if (text.includes(formSubmissionMarker)) return true;
  if (formPresetIds.has(conversation?.preset_id) && formStartCommands.has(text)) return true;
  if (creativeIntentKeywords.some((keyword) => text.includes(normalize(keyword)))) return true;
  return Boolean(
    conversation?.title &&
    conversation.title !== "新对话" &&
    isWorkflowConfirmation(content)
  );
}

function enabledSkills(db) {
  return db.prepare("SELECT * FROM skills WHERE enabled = 1 ORDER BY id").all().map((skill) => ({
    ...skill,
    manifest: parseJson(skill.manifest_json, {})
  }));
}

function selectSkills(message, preset, skills) {
  const text = normalize(message);
  const benchmarkOneShot = preset.id === "benchmark-mode" && isBenchmarkOneShot(message);
  const iterationPreset = iterationPresetIds.has(preset.id);
  const matched = skills.filter((skill) => {
    const manifest = skill.manifest || {};
    const triggers = Array.isArray(manifest.triggers) ? manifest.triggers : [];
    return triggers.some((trigger) => text.includes(normalize(trigger)));
  });

  const stageHints = preset.id === "benchmark-mode"
    ? benchmarkOneShot
      ? [benchmarkPrimarySkillId]
      : benchmarkDefaultSkills
    : iterationPreset
      ? [mandatoryScriptRuleSkillId]
    : ["overseas-creation-mode", "form-overseas-creation-mode"].includes(preset.id)
      ? overseasCreationDefaultSkills
      : creationDefaultSkills;

  const selected = [];
  const requiredIds = preset.id === "benchmark-mode"
    ? [benchmarkPrimarySkillId, mandatoryScriptRuleSkillId]
    : iterationPreset
      ? [mandatoryScriptRuleSkillId]
    : [mandatoryScriptRuleSkillId];
  const requiredSkills = requiredIds
    .map((id) => skills.find((item) => item.id === id))
    .filter(Boolean);
  for (const skill of requiredSkills) selected.push(skill);
  for (const skill of [...matched, ...skills.filter((item) => stageHints.includes(item.id))]) {
    if (!selected.some((item) => item.id === skill.id)) selected.push(skill);
  }

  if (text.includes("审核") || text.includes("检查") || text.includes("评分")) {
    for (const id of ["script-review", "continuity-check"]) {
      const skill = skills.find((item) => item.id === id);
      if (skill && !selected.some((item) => item.id === id)) selected.push(skill);
    }
  }

  if (text.includes("重写") || text.includes("修改")) {
    const skill = skills.find((item) => item.id === "targeted-rewrite");
    if (skill && !selected.some((item) => item.id === skill.id)) selected.push(skill);
  }

  const limit = ["overseas-creation-mode", "form-overseas-creation-mode"].includes(preset.id) ? 8 : 6;
  const requiredSkillIds = new Set(requiredSkills.map((item) => item.id));
  const limited = [
    ...requiredSkills,
    ...selected
      .filter((item) => !requiredSkillIds.has(item.id))
      .slice(0, Math.max(0, limit - requiredSkills.length))
  ];
  if (["creation-mode", "form-creation-mode", "overseas-creation-mode", "form-overseas-creation-mode"].includes(preset.id)) {
    const redlineId = ["overseas-creation-mode", "form-overseas-creation-mode"].includes(preset.id)
      ? "creation-redline-global"
      : "creation-redline-check";
    const redline = skills.find((item) => item.id === redlineId);
    if (redline && !limited.some((item) => item.id === redline.id)) {
      if (limited.length >= limit) limited[limited.length - 1] = redline;
      else limited.push(redline);
    }
  }
  return limited;
}

function detectGenre(message) {
  const text = normalize(message);
  const genres = [
    ["家庭伦理", ["婆媳", "家庭", "亲家", "婚房", "继承"]],
    ["悬疑犯罪", ["悬疑", "刑侦", "案件", "犯罪", "反转"]],
    ["霸总甜宠", ["甜宠", "霸总", "闪婚", "先婚后爱"]],
    ["逆袭打脸", ["逆袭", "打脸", "赘婿", "战神", "马甲"]],
    ["穿越重生", ["穿越", "重生", "系统", "穿书", "金手指"]],
    ["古装仙侠", ["古装", "仙侠", "修仙", "宫斗", "权谋"]],
    ["现实成长", ["现实", "女性成长", "乡村", "反诈", "非遗"]]
  ];
  for (const [genre, words] of genres) {
    if (words.some((word) => text.includes(normalize(word)))) return genre;
  }
  return "待识别";
}

export function routeConversationMessage(
  db,
  conversation,
  content,
  knowledgeHits = [],
  attachmentInfo = []
) {
  const preset = db.prepare("SELECT * FROM agent_presets WHERE id = ?").get(conversation.preset_id);
  if (!preset) throw new Error("Agent preset not found");

  const directReply = directGeneralReply(content);
  if (directReply) {
    return {
      reply: directReply,
      directReply,
      general: true,
      skillIds: [],
      genre: "",
      mode: "通用对话"
    };
  }

  if (!hasCreativeIntent(content, attachmentInfo, conversation)) {
    return {
      reply: "当前未配置模型，配置并测试连通性后可以直接进行普通问答。若要开始剧本创作，请输入题材、故事想法或上传相关文件。",
      general: true,
      skillIds: [],
      genre: "",
      mode: "通用对话"
    };
  }

  const redlineAudit = evaluateCreationRedline(content);
  const benchmarkOneShot = preset.id === "benchmark-mode" && (
    isBenchmarkOneShot(content) || isBenchmarkScriptAttachment(attachmentInfo, content)
  );
  const benchmarkPolicy = preset.id === "benchmark-mode"
    ? evaluateBenchmarkPolicy(content)
    : null;
  if (benchmarkPolicy && benchmarkOneShot) {
    benchmarkPolicy.officialWorkflowRequested = true;
    benchmarkPolicy.allowedMode = "reskin";
  }
  const workflow = parseWorkflowState(conversation.workflow_json, preset.id);
  if (redlineAudit.blockers.length) {
    const blockerText = redlineAudit.blockers
      .map((item) => `${item.level}：${item.reason}（命中：${item.evidence}）`)
      .join("\n");
    return {
      reply: [
        "当前需求触发 L0 红线，已停止进入创作流程。",
        blockerText,
        "请先删除或改写相关设定，再继续。"
      ].join("\n\n"),
      directReply: [
        "当前需求触发 L0 红线，已停止进入创作流程。",
        blockerText,
        "请先删除或改写相关设定，再继续。"
      ].join("\n\n"),
      general: true,
      redlineAudit,
      benchmarkPolicy,
      workflow,
      skillIds: [],
      genre: "",
      mode: "创作模式"
    };
  }

  const skills = enabledSkills(db);
  const skillSelection = selectSkills(content, preset, skills);
  const genre = detectGenre(content);
  const isFormPreset = formPresetIds.has(preset.id);
  const isIterationPreset = iterationPresetIds.has(preset.id);
  const isOverseasPreset = ["overseas-creation-mode", "form-overseas-creation-mode"].includes(preset.id);
  const isFormSubmission = isFormPreset && content.includes(formSubmissionMarker);
  const mode = preset.id === "benchmark-mode"
    ? "复刻模式"
    : isIterationPreset
      ? "迭代模式"
    : isOverseasPreset
      ? isFormPreset ? "海外创作模式(手动)" : "海外创作模式(自动)"
      : isFormPreset ? "国内创作模式(手动)" : "国内创作模式(自动)";
  const knowledgeLine = knowledgeHits.length
    ? `已检索知识库：${knowledgeHits.map((hit) => hit.title).join("、")}`
    : "知识库未检索到直接匹配内容";
  const attachmentLine = attachmentInfo.length
    ? `已关联文件：${attachmentInfo.map((item) => item.name).join("、")}`
    : null;

  if (isIterationPreset) {
    const iterationRequested = /迭代/.test(content);
    let reply;
    if (!attachmentInfo.length) {
      reply = [
        "已进入迭代模式。",
        "",
        "请先手动导入原型剧本，然后在对话框输入“对此剧本进行迭代”。",
        "导入方式：把剧本文件拖进对话框，或使用附件按钮选择文件。"
      ].join("\n");
    } else if (!iterationRequested) {
      reply = [
        "已进入迭代模式。",
        "",
        `已读取原型剧本：${attachmentInfo.map((item) => item.name).join("、")}`,
        "请在对话框输入“对此剧本进行迭代”，我再启动体检和迭代流程。"
      ].join("\n");
    } else {
      reply = [
        "已进入迭代模式。",
        "",
        `已读取原型剧本：${attachmentInfo.map((item) => item.name).join("、")}`,
        "将按《短剧创作引擎》的修改模式口径执行：",
        "爆款体检卡 → N1 靶位确认 → 按卡段全本重出迭代稿 → 守恒对账 → 视频号过审清单 → N2 交付确认。",
        knowledgeLine,
        "",
        "在 N1 靶位优先级确认前，我不会动笔写迭代稿。"
      ].join("\n");
    }
    return {
      reply,
      skillIds: skillSelection.map((skill) => skill.id),
      genre,
      mode,
      redlineAudit,
      benchmarkPolicy: null,
      workflow,
      formSubmission: false
    };
  }

  if (isFormPreset && workflow.stage === "requirements" && !isFormSubmission) {
    const formSpec = isOverseasPreset ? overseasFormSpec : domesticFormSpec;
    const directStart = formStartCommands.has(normalize(content));
    return {
      reply: [
        `已进入${mode}。`,
        "",
        directStart
          ? "已为你打开创作参数表单。无需先写故事想法，直接选择参数并提交即可。"
          : "请填写会话中的创作参数表单。提交后会自动锁定参数，进入选型、故事引擎、分集大纲和剧本生成。",
        knowledgeLine,
        ...(attachmentLine ? [attachmentLine] : [])
      ].join("\n"),
      skillIds: skillSelection.map((skill) => skill.id),
      genre,
      mode,
      redlineAudit,
      benchmarkPolicy,
      workflow,
      formSpec,
      formSubmission: false
    };
  }

  let reply;
  if (preset.id === "benchmark-mode") {
    reply = benchmarkOneShot
      ? [
        `已进入${mode}。`,
        "",
        "将按《短剧修复换皮》Skill 一步跑到底：阶段一修复规整 → 阶段二完整换皮 → 格式与骨架自检 → 输出修复版、换皮版、整理报告和换皮对照表。",
        "",
        `本轮识别类型：${genre}`,
        `已选择 Skills：${skillSelection.map((skill) => skill.name).join("、")}`,
        knowledgeLine,
        ...(attachmentLine ? [attachmentLine] : []),
        "",
        "不中途提问、不等待逐阶段确认；只有原稿集数矛盾、正文大面积缺失或关键人物关系无法推定时才停下。"
      ].join("\n")
      : [
        `已进入${mode}。`,
        "",
        "我会先分析参考原稿的钩子、结构、人物关系、冲突升级、转场和兑现方式，再生成差异化方案，不复制原台词和独有表达。",
        "",
        `本轮识别类型：${genre}`,
        `已选择 Skills：${skillSelection.map((skill) => skill.name).join("、")}`,
        `当前阶段：${workflow.stage === "requirements" ? "需求访谈" : workflow.stage}`,
        knowledgeLine,
        ...(attachmentLine ? [attachmentLine] : []),
        "",
        "请提供或上传复刻原稿，并确认以下信息：",
        ...(benchmarkPolicy?.warnings?.map((item) => `注意：${item}`) || []),
        ...benchmarkQuestionSet.map((question, index) => `${index + 1}. ${question}`),
        "",
        buildBenchmarkPrompt(benchmarkPolicy)
      ].join("\n");
  } else if (isOverseasPreset) {
    reply = [
      `已进入${mode}。`,
      "",
      isFormSubmission
        ? "创作参数表单已收到，参数已锁定。"
        : "我会自动补全目标市场、语言、平台、分级、受众和创作参数，缺失值会明确标注为自动补全。",
      "",
      `初步识别类型：${genre}`,
      `已选择 Skills：${skillSelection.map((skill) => skill.name).join("、")}`,
      knowledgeLine,
      ...(attachmentLine ? [attachmentLine] : []),
      "",
      "当前使用海外通用安全框架，不代表任何国家的正式法律意见或平台通过结果。最终上线前仍需当地人工复核。",
      "接下来依次执行：市场适配 → 文化本地化 → 选型与防雷同 → 故事引擎 → 分集大纲 → 剧本初稿 → 当地合规审核 → 结构检查 → 质量评分 → 定向重写。"
    ].join("\n");
  } else {
    reply = [
      `已进入${mode}。`,
      "",
      isFormSubmission
        ? "创作参数表单已收到，参数已锁定。"
        : "我会根据你的想法自动补全题材、走向、钩子、反转、男女频、受众、年龄和特殊设定，不再重复问卷。",
      "",
      `初步识别类型：${genre}`,
      `已选择 Skills：${skillSelection.map((skill) => skill.name).join("、")}`,
      knowledgeLine,
      ...(attachmentLine ? [attachmentLine] : []),
      "",
      "接下来我会自动按以下顺序工作：",
      "需求访谈 → 类型识别 → 选型与防雷同 → 设定卡 → 故事引擎 → 故事走向 → 分集大纲 → 剧本初稿 → 硬红线审核 → 结构检查 → 质量评分 → 人工终审 → 定向重写。",
      "",
      creationRedlineSummary,
      ...(redlineAudit.rewrites.length
        ? ["", `L1 必改项：${redlineAudit.rewrites.map((item) => item.reason).join("、")}`]
        : []),
      ...(redlineAudit.cautions.length
        ? [`L2 慎用项：${redlineAudit.cautions.map((item) => item.reason).join("、")}`]
        : []),
      "",
      buildWorkflowPrompt(workflow)
    ].join("\n");
  }

  return {
    reply,
    skillIds: skillSelection.map((skill) => skill.id),
    genre,
    mode,
    redlineAudit,
    benchmarkPolicy,
    workflow,
    formSubmission: isFormSubmission
  };
}
