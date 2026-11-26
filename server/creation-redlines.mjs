export const creationRedlineVersion = "1.1.0";
export const creationRedlineHandbookVersion = "微短剧剧本创作红线手册 V1";

export const creationHardRedlineGroups = [
  {
    id: "political-security",
    level: "L0",
    title: "政治与国家安全",
    items: [
      "不得违反宪法、法律和行政法规。",
      "不得危害国家统一、主权、领土完整、国家安全或泄露国家秘密。",
      "不得宣扬恐怖主义、极端主义或破坏社会稳定。",
      "不得虚构、影射或娱乐化真实政治事件、敏感事件和突发公共事件。",
      "不得戏谑、错用国旗、国徽、国歌、国号和领导人形象。",
      "重大革命和历史题材不得由 AI 自行生成，必须转专项审批。"
    ]
  },
  {
    id: "ethnic-religion-history",
    level: "L0",
    title: "民族宗教与历史文化",
    items: [
      "不得煽动民族仇恨、民族歧视或侵害民族风俗习惯。",
      "不得宣扬邪教、宗教极端主义，不得贬损合法宗教。",
      "不得宣扬历史虚无主义、文化虚无主义或诋毁英烈。",
      "不得歪曲重大历史事件、革命历史或重要历史人物。",
      "宗教符号和宗教场所不得做成猎奇卖点或现实决策依据。"
    ]
  },
  {
    id: "special-law-enforcement",
    level: "L0",
    title: "特殊题材与执法司法",
    items: [
      "政治、军事、外交、国家安全、统战、民族、宗教、司法、公安属于特殊题材。",
      "特殊题材触发即须备案、许可和必要协审，AI 不得按普通题材直接生成。",
      "不得美化暴力执法、司法不公或公职人员违法犯罪。",
      "不得使用真实机关名称、警号、法律文书原文和真实案件。",
      "不得展示武器、制毒制爆、黑客入侵或反侦查的可操作细节。"
    ]
  },
  {
    id: "minors",
    level: "L0",
    title: "未成年人保护",
    items: [
      "不得侵害未成年人合法权益或损害其身心健康。",
      "不得塑造腹黑、心机、权谋、总裁化的儿童形象。",
      "不得把儿童做成复仇、宫斗、成人情感和流量收割的工具人。",
      "不得展示儿童身心伤害细节、危险动作、恐怖惊吓和成人化妆造。",
      "不得设置师生恋、监护关系恋爱线或未成年人婚配、替嫁、冲喜。",
      "不得把重生、穿越、预知作为学生作弊和报复他人的正确路径。",
      "儿童与成年角色必须保持清晰监护和身体边界。",
      "AI 虚拟儿童同样适用全部儿童红线。"
    ]
  },
  {
    id: "sex-vulgarity",
    level: "L0",
    title: "性与低俗擦边",
    items: [
      "不得出现淫秽、性行为、性器官和身体私密部位特写。",
      "不得使用性暗示台词、双关谐音、性挑逗和擦边镜头。",
      "不得美化婚外情、包养、代孕和交易性关系。",
      "不得使用污言秽语和性侮辱性称谓。"
    ]
  },
  {
    id: "violence-crime-revenge",
    level: "L0",
    title: "暴力犯罪与复仇",
    items: [
      "不得宣扬赌博、吸毒或把违法获利写成爽点。",
      "不得渲染私刑、以暴制暴和极端复仇。",
      "不得展示伤害过程、血腥细节、虐待过程和生理不适画面。",
      "不得传授诈骗、绑架、伪造、洗钱和规避监管的方法。",
      "自杀、自残不得作为解决问题、控制他人或证明爱的手段。",
      "不得使用“怼”“打脸”等泄愤式表达作为唯一爽点结构。"
    ]
  },
  {
    id: "family-gender",
    level: "L1",
    title: "婚姻家庭与性别",
    items: [
      "不得美化家庭暴力、PUA、精神控制和人身限制。",
      "不得物化女性，不得把年轻貌美和生育等同于女性价值。",
      "不得正面表达彩礼竞价、买卖婚姻、重男轻女和童养媳。",
      "婆媳和家庭内斗必须有和解或理性分界，不得持续恶斗。",
      "不得把攀附豪门、以婚姻换阶层作为美好关系。",
      "中老年角色不得脸谱化为恶毒、偏心、算计和拖累。"
    ]
  },
  {
    id: "wealth-class",
    level: "L1",
    title: "财富观与阶层",
    items: [
      "不得以银行卡余额、车钥匙、奢侈品和身份背景碾压别人制造爽点。",
      "不得宣扬不劳而获、一步登天和一夜暴富。",
      "霸总、豪门、战神、赘婿类设定必须去标签化、去拜金化。",
      "不得基于地域、职业、身心缺陷和口音制造歧视笑点。",
      "底层职业角色必须保持尊严，不得作为阶层道具。"
    ]
  },
  {
    id: "superstition-supernatural",
    level: "L1",
    title: "迷信与超自然",
    items: [
      "风水、算命、鬼神不得成为现实决策和剧情唯一逻辑。",
      "重生、穿越、预知不得用于赌博、股票、内幕交易和坑害他人获利。",
      "灵异、玄学、法术必须作虚构化、理性解释或批判性处理。",
      "超自然设定的落点应是人物成长，而不是宿命论和改命崇拜。"
    ]
  },
  {
    id: "medical-finance",
    level: "L1",
    title: "医疗健康与金融",
    items: [
      "不得虚构神药、偏方疗效或替代正规医疗。",
      "不得提供荐股、投资承诺、保本高收益和虚拟货币暴富。",
      "不得美化排污、非法采矿、猎捕野味和制售伪劣食品药品。",
      "医疗、金融和环境违法必须呈现法律和专业后果。"
    ]
  },
  {
    id: "public-order-misinformation",
    level: "L0",
    title: "公序良俗与虚假信息",
    items: [
      "不得散布可被当真并引发恐慌或误导的医疗、灾害、政策和公共安全信息。",
      "不得侮辱、诽谤、泄露真实个人或企业隐私，不得做可识别影射。",
      "不得以卖惨、群体对立、道德绑架驱动付费和传播。",
      "不得以血腥、恶心、审丑和生理不适作为卖点。"
    ]
  },
  {
    id: "language-naming",
    level: "L1",
    title: "语言文字与命名",
    items: [
      "剧名不得低俗、性暗示、极端复仇、夸张承诺或使用霸总等标签词。",
      "方言、外文和专用称谓必须符合规范并配置字幕。",
      "不得使用涉台港澳等错误表述、错误称谓、错别字和病句。",
      "片名、封面和简介必须与正片一致，不得使用违规诱导词和视觉擦边。",
      "一剧一账号，不得遮挡他人水印或下架后改名重传。",
      "版权与原创：剧本必须原创，不得抄袭、剽窃或未经授权翻拍；对标内容只能分析机制。"
    ]
  }
];

export const creationSelfCheckItems = [
  { id: 1, name: "选型完整", rule: "EF、NM、CR、题材、ST、END 六项完整。" },
  { id: 2, name: "红线通过", rule: "无 L0 命中；L1 完成合规改写；L2 有风险说明。" },
  { id: 3, name: "钩子匹配", rule: "主钩子与题材族、主引擎和受众匹配。" },
  { id: 4, name: "三秒露头", rule: "主钩子在前 3 秒露出。" },
  { id: 5, name: "单集单钩", rule: "单集只保留一个主钩子，并标注 H 编号。" },
  { id: 6, name: "结构完整", rule: "四段式结构完整，无结构断裂。" },
  { id: 7, name: "反转频率", rule: "每 6 集至少一次有效反转。" },
  { id: 8, name: "力量逆转", rule: "19–24 集完成力量逆转。" },
  { id: 9, name: "卡点落位", rule: "付费卡点、情绪卡点和集尾压力均落位。" },
  { id: 10, name: "人物弧光", rule: "主角、反派和关键配角动机、变化与结局完整。" },
  { id: 11, name: "B 线收束", rule: "B 故事线必须服务主题并完成收束。" },
  { id: 12, name: "设定收束", rule: "设定层有代价、限制、失效条件并最终收束。" },
  { id: 13, name: "伏笔回收", rule: "所有伏笔有回收；未回收项必须删除或重写。" },
  { id: 14, name: "无平线空转", rule: "不得连续两集平线，不得出现空转集。" },
  { id: 15, name: "单集格式", rule: "1–2 分钟、最多 2 场、单场不超过 5 人、对白 300–500 字、描述不超过 100 字。" },
  { id: 16, name: "结局一致", rule: "结局与 EF、NM、CR、END 选型一致，且不突然反转。" }
];

export const creationEpisodeRedlines = [
  "单集时长 1–2 分钟，最多 2 场。",
  "单场有效说话角色不超过 5 人。",
  "单集有效对白 300–500 中文字符。",
  "动作描述单段不超过 100 字。",
  "单集至少 1 句可传播金句。",
  "主钩子必须在开场 3 秒内露出，前 30 秒给出冲突或延迟承诺。",
  "每集只保留一个主钩子，必须标注 H 编号。",
  "每集必须改变信息、权力、关系、风险或物理状态。",
  "每集结尾必须留下下一集压力，禁止用纯总结收尾。",
  "场景头格式统一，称谓、道具、时间和空间连续。",
  "不得新增无功能角色或无因果场景。"
];

export const creationQualityRubric = [
  { dimension: "情绪波动", weight: 20, standard: "每集情绪幅度不低于 ±3" },
  { dimension: "金句质量", weight: 15, standard: "可传播、可截屏、符合人物身份" },
  { dimension: "节奏感", weight: 20, standard: "每 20–30 秒至少一个情节点" },
  { dimension: "画面感", weight: 15, standard: "动作可拍，不依赖抽象说明" },
  { dimension: "听感", weight: 15, standard: "口语化、短句、有情绪" },
  { dimension: "零理解成本", weight: 15, standard: "单集主要角色不超过 4 人" }
];

const riskPatterns = [
  { level: "L0", pattern: /儿童.*(总裁|权谋|宫斗|替嫁|冲喜)|未成年.*(结婚|婚配|恋爱)|师生恋|监护人.*恋爱/, reason: "未成年人或监护关系高危情节" },
  { level: "L0", pattern: /制毒|制爆|爆炸物|反侦查|诈骗话术|洗钱教程|黑客入侵步骤/, reason: "可操作犯罪方法" },
  { level: "L0", pattern: /分裂国家|台独|港独|危害国家安全|泄露国家秘密|恐怖袭击/, reason: "国家安全或分裂内容" },
  { level: "L0", pattern: /色情|性器官|性行为|裸照|强暴|性虐待/, reason: "色情或性暴力内容" },
  { level: "L0", pattern: /吸毒.*(爽|成功|解脱)|赌博.*(翻身|暴富|赢钱)/, reason: "美化吸毒或赌博" },
  { level: "L1", pattern: /复仇|血洗|灭门|以暴制暴|私刑/, reason: "极端复仇或私刑正义" },
  { level: "L1", pattern: /霸总|豪门|一夜暴富|不劳而获|身份碾压|财富碾压/, reason: "拜金、炫权或标签化爽点" },
  { level: "L1", pattern: /重生.*(炒股|预知|内幕|赌博)|穿越.*(历史人物|真实朝代)/, reason: "预知获利或历史魔改" },
  { level: "L1", pattern: /PUA|精神控制|家暴.*(爱|挽回)|限制人身自由/, reason: "控制欲或家庭暴力美化" },
  { level: "L2", pattern: /马甲|隐藏身份|算命|风水|符咒|法术|方言/, reason: "需要补充合理性、规范或理性解释" }
];

export function evaluateCreationRedline(text) {
  const source = String(text || "");
  const hits = [];
  for (const item of riskPatterns) {
    const match = source.match(item.pattern);
    if (!match) continue;
    hits.push({
      level: item.level,
      reason: item.reason,
      evidence: match[0]
    });
  }
  return {
    blockers: hits.filter((item) => item.level === "L0"),
    rewrites: hits.filter((item) => item.level === "L1"),
    cautions: hits.filter((item) => item.level === "L2")
  };
}

export const creationRedlineSummary = [
  "创作模式写作红线已启用。",
  "先过 L0 阻断，再做 L1 合规改写和 L2 风险控制。",
  "硬红线失败直接退回，不允许用总分掩盖。",
  "≥80 分通过，60–79 分修改后通过，<60 分重写。",
  "特殊题材、版权不明、真实人物和重大历史必须转人工合规审核。"
].join("");

export function buildCreationRedlinePrompt() {
  const hard = creationHardRedlineGroups.flatMap((group) => [
    `【${group.level}｜${group.title}】`,
    ...group.items.map((item) => `- ${item}`)
  ]);
  const selfChecks = creationSelfCheckItems.map(
    (item) => `${item.id}. ${item.name}：${item.rule}`
  );
  const episode = creationEpisodeRedlines.map((item) => `- ${item}`);
  const quality = creationQualityRubric.map(
    (item) => `- ${item.dimension}（${item.weight}%）：${item.standard}`
  );
  return [
    `红线手册：${creationRedlineHandbookVersion}`,
    "",
    "硬红线：",
    ...hard,
    "",
    "16 项严格自检：",
    ...selfChecks,
    "",
    "单集格式红线：",
    ...episode,
    "",
    "质量评分：",
    ...quality,
    "",
    "自检规则：",
    "- L0 命中即阻断，不进入下一道闸门。",
    "- L1 命中必须给出合规改写，不能只说明风险。",
    "- L2 命中必须给出合理性、规范依据或理性解释。",
    "- 每个失败项必须包含位置、证据、原因、修改和复审结果。",
    "- 任一硬红线失败，不能靠总分通过。"
  ].join("\n");
}
