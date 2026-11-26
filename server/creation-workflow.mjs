/*
 * 创作、复刻和迭代各自维护独立阶段表。阶段推进依赖用户确认，不能由单次模型回复
 * 自动跨过确认点；新增阶段时还要同步前端 workflowStages。
 */
const autoCreationWorkflowStages = [
  {
    id: "requirements",
    name: "自动识别",
    instruction: "从用户想法中自动推断题材、走向、钩子、反转、男女频、受众、年龄和特殊设定；信息不足时使用明确默认值，不重复问卷。"
  },
  {
    id: "selection",
    name: "选型与防雷同",
    instruction: "确定 EF、NM、CR、题材、ST、END，并至少替换两项差异化变量。"
  },
  {
    id: "setup",
    name: "设定卡",
    instruction: "输出主角、对手、核心关系、设定代价、限制和失效条件。"
  },
  {
    id: "story_engine",
    name: "故事引擎",
    instruction: "明确主线目标、核心冲突、四段式结构、反派层级与结局方向。"
  },
  {
    id: "outline",
    name: "分集大纲",
    instruction: "输出 B1-B7 结构、每集事件、信息增量、钩子、反转和卡点。"
  },
  {
    id: "episodes",
    name: "剧本创作",
    instruction: "按确认的大纲写剧本，执行单集格式和红线，不擅自改选型。"
  },
  {
    id: "review",
    name: "审核与自检",
    instruction: "逐项执行 16 项严格自检，输出位置、证据、原因、修改和复审结果。"
  },
  {
    id: "rewrite",
    name: "定向重写",
    instruction: "只修改失败项及其相邻因果，不改变已锁定选型和已兑现事实。"
  },
  {
    id: "complete",
    name: "完成",
    instruction: "汇总交付内容、剩余风险、人工审核项和后续行动，并输出“## 项目自我学习”区块，提炼有效钩子、冲突结构、反转、节奏、红线问题和可复用写作规则。"
  }
];

const formCreationWorkflowStages = [
  {
    id: "requirements",
    name: "表单参数",
    instruction: "先在会话中形成创作参数表单，收集题材、走向、钩子、反转、男女频、受众、年龄和特殊设定；收到提交后再进入选型。"
  },
  ...autoCreationWorkflowStages.slice(1)
];

const benchmarkWorkflowStages = [
  {
    id: "source",
    name: "复刻导入",
    instruction: "确认复刻原稿、版权状态、授权范围和使用边界。"
  },
  {
    id: "analysis",
    name: "机制拆解",
    instruction: "拆解钩子、结构、人物、冲突、反转、卡点、语域和关系网。"
  },
  {
    id: "differentiation",
    name: "差异锚点",
    instruction: "至少确定四项差异，并建立 A/B/C 换皮边界。"
  },
  {
    id: "reskin_plan",
    name: "换皮方案",
    instruction: "完成剧名、人名、称谓、场景、机构、道具和专有名词映射。"
  },
  {
    id: "outline",
    name: "新大纲",
    instruction: "生成新剧大纲，保持骨架和节拍不变。"
  },
  {
    id: "episodes",
    name: "新剧本",
    instruction: "执行 A 级替换、B 级微调和 C 级保护。"
  },
  {
    id: "review",
    name: "骨架校验",
    instruction: "检查场次一一对应、动作行、人物行、旧名残留、语域越档和正文标记。"
  },
  {
    id: "complete",
    name: "完成",
    instruction: "汇总换皮对照表、校验结果和未换项清单，并输出“## 项目自我学习”区块，提炼有效骨架、差异锚点、旧名残留风险和可复用换皮规则。"
  }
];

const iterationWorkflowStages = [
  {
    id: "source",
    name: "原型导入",
    instruction: "确认用户已手动导入完整原型剧本，并登记原稿基本信息。"
  },
  {
    id: "checkup",
    name: "爆款体检卡",
    instruction: "运行 synthesize_checkup.py 和可用的扫描器，输出机器可复算体检卡；缺失工具标 SKIP。"
  },
  {
    id: "plan",
    name: "迭代方案",
    instruction: "基于体检卡输出靶位表、骨架免动白名单和迭代方案，进入 N1 检查点等待用户确认。"
  },
  {
    id: "draft",
    name: "卡段迭代稿",
    instruction: "按卡段全本重出迭代稿，未动处标“未动”，每集执行单集自检。"
  },
  {
    id: "conservation",
    name: "守恒对账",
    instruction: "运行 scan_iter_delta.py，核对结构、体量、爽点和资产守恒。"
  },
  {
    id: "review",
    name: "过审复核",
    instruction: "运行 scan_review_risk.py，按视频号宽线输出 A/B 级处置和人工复核项；进入 N2 检查点。"
  },
  {
    id: "complete",
    name: "迭代完成",
    instruction: "汇总迭代报告、原↔改对照表、守恒对账和过审清单，形成全剧总账。"
  }
];

function stagesFor(presetId) {
  if (presetId === "benchmark-mode") return benchmarkWorkflowStages;
  if (presetId === "iteration-mode") return iterationWorkflowStages;
  if (["form-creation-mode", "form-overseas-creation-mode"].includes(presetId)) {
    return formCreationWorkflowStages;
  }
  return autoCreationWorkflowStages;
}

const confirmationPattern = /^(确认|可以|继续|下一步|没问题|按这个|开始写|进入下一步|就这么做|通过)/;

export function isWorkflowConfirmation(value) {
  return confirmationPattern.test(String(value || "").trim().toLowerCase());
}

export function createWorkflowState(presetId = "creation-mode") {
  const stages = stagesFor(presetId);
  return {
    version: 1,
    presetId,
    stage: stages[0].id,
    history: [],
    updatedAt: new Date().toISOString()
  };
}

export function parseWorkflowState(value, presetId = "creation-mode") {
  try {
    const parsed = typeof value === "string" ? JSON.parse(value || "{}") : value;
    if (!parsed || typeof parsed !== "object") return createWorkflowState(presetId);
    const stages = stagesFor(parsed.presetId || presetId);
    if (!stages.some((stage) => stage.id === parsed.stage)) {
      return createWorkflowState(presetId);
    }
    return {
      version: 1,
      presetId: parsed.presetId || presetId,
      stage: parsed.stage,
      history: Array.isArray(parsed.history) ? parsed.history.slice(-50) : [],
      updatedAt: parsed.updatedAt || new Date().toISOString(),
      completedAt: parsed.completedAt || null,
      projectId: parsed.projectId || null,
      projectName: parsed.projectName || null,
      knowledgePath: parsed.knowledgePath || null
    };
  } catch {
    return createWorkflowState(presetId);
  }
}

export function workflowProgress(state) {
  const safe = parseWorkflowState(state);
  const stages = stagesFor(safe.presetId);
  const index = stages.findIndex((stage) => stage.id === safe.stage);
  return {
    currentIndex: index,
    total: stages.length,
    percent: Math.round(((index + 1) / stages.length) * 100)
  };
}

export function advanceWorkflow(state, userContent) {
  const current = parseWorkflowState(state);
  const text = String(userContent || "").trim().toLowerCase();
  if (!confirmationPattern.test(text)) return current;
  const stages = stagesFor(current.presetId);
  const index = stages.findIndex((stage) => stage.id === current.stage);
  if (index < 0 || index >= stages.length - 1) return current;
  const nextStage = stages[index + 1];
  return {
    ...current,
    stage: nextStage.id,
    history: [
      ...current.history,
      {
        from: current.stage,
        to: nextStage.id,
        confirmedAt: new Date().toISOString(),
        userText: String(userContent || "").slice(0, 200)
      }
    ].slice(-50),
    updatedAt: new Date().toISOString()
  };
}

export function buildWorkflowPrompt(state) {
  const current = parseWorkflowState(state);
  const stages = stagesFor(current.presetId);
  const activeIndex = stages.findIndex((stage) => stage.id === current.stage);
  return [
    `当前创作阶段：${stages[activeIndex]?.name || "需求访谈"}`,
    `阶段要求：${stages[activeIndex]?.instruction || ""}`,
    "流程：",
    ...stages.map((stage, index) => {
      const marker = index < activeIndex ? "已完成" : index === activeIndex ? "当前" : "待执行";
      return `${index + 1}. ${stage.name} [${marker}]`;
    }),
    "除非用户明确确认或要求进入下一步，否则不得越过当前阶段。",
    "用户没有确认时，只完成当前阶段并说明需要确认的内容。"
  ].join("\n");
}

export function listWorkflowStages(presetId = "creation-mode") {
  return stagesFor(presetId).map((stage) => ({ ...stage }));
}
