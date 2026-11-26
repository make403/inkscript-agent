import test from "node:test";
import assert from "node:assert/strict";
import { mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { createDatabase } from "./database.mjs";
import { routeConversationMessage } from "./agent-router.mjs";

test("creation mode selects skills and detects genre", () => {
  const dir = mkdtempSync(join(tmpdir(), "inkScript-router-"));
  const db = createDatabase(dir);
  try {
    const conversation = { preset_id: "creation-mode" };
    const result = routeConversationMessage(db, conversation, "写一个婆媳冲突、女主隐藏身份的后悔流短剧");
    assert.equal(result.mode, "国内创作模式(自动)");
    assert.equal(result.genre, "家庭伦理");
    assert.equal(result.skillIds[0], "script-generation-rules");
    assert.ok(result.skillIds.includes("requirement-interview"));
    assert.ok(result.skillIds.includes("creative-selection"));
    assert.ok(result.skillIds.includes("creation-redline-check"));
    assert.match(result.reply, /自动补全/);
    assert.match(result.reply, /写作红线已启用/);
    assert.match(result.reply, /硬红线失败直接退回/);
  } finally {
    db.close();
    rmSync(dir, { recursive: true, force: true, maxRetries: 10, retryDelay: 50 });
  }
});

test("overseas creation mode requires market and loads global skills", () => {
  const dir = mkdtempSync(join(tmpdir(), "inkScript-router-global-"));
  const db = createDatabase(dir);
  try {
    const conversation = { preset_id: "overseas-creation-mode" };
    const result = routeConversationMessage(db, conversation, "写一个面向北美观众的悬疑短剧");
    assert.equal(result.mode, "海外创作模式(自动)");
    assert.equal(result.skillIds[0], "script-generation-rules");
    assert.ok(result.skillIds.includes("creation-redline-global"));
    assert.ok(result.skillIds.includes("cultural-localization"));
    assert.ok(result.skillIds.includes("market-format-adaptation"));
    assert.match(result.reply, /自动补全/);
    assert.match(result.reply, /不代表任何国家的正式法律意见/);
  } finally {
    db.close();
    rmSync(dir, { recursive: true, force: true, maxRetries: 10, retryDelay: 50 });
  }
});

test("domestic form mode returns creation parameters form", () => {
  const dir = mkdtempSync(join(tmpdir(), "inkScript-router-form-"));
  const db = createDatabase(dir);
  try {
    const conversation = {
      preset_id: "form-creation-mode",
      title: "新对话",
      workflow_json: JSON.stringify({
        version: 1,
        presetId: "form-creation-mode",
        stage: "requirements",
        history: [],
        updatedAt: new Date().toISOString()
      })
    };
    const result = routeConversationMessage(db, conversation, "写一个家庭逆袭短剧");
    assert.equal(result.mode, "国内创作模式(手动)");
    assert.equal(result.skillIds[0], "script-generation-rules");
    assert.equal(result.formSpec.id, "domestic-creation-form");
    assert.equal(result.formSpec.version, "v1.0.0");
    const fields = Object.fromEntries(result.formSpec.fields.map((field) => [field.id, field]));
    assert.equal(fields.platform.type, "multi");
    assert.equal(fields.motif.type, "multi");
    assert.equal(fields.engine.type, "multi");
    assert.equal(fields.engineSubtype.type, "multi");
    assert.equal(fields.themeAxis.type, "multi");
    assert.equal(fields.differentiation1.type, "multi");
    assert.equal(fields.rhythmType.options.length, 5);
    assert.equal(fields.cardPointTypes.options.length, 6);
    assert.equal(fields.cardPointTypes.defaultValue.length, 6);
    assert.equal(fields.faceSlapMethods.options.length, 5);
    assert.equal(fields.engineSubtype.options.length, 101);
    assert.equal(fields.themeAxis.options.length, 106);
    assert.equal(fields.themeFamily.options.length, 69);
    assert.equal(fields.reference.options.length, 139);
    assert.ok(Array.isArray(fields.platform.defaultValue));
    assert.ok(fields.platform.defaultValue[0].startsWith("平台·视频号｜"));
    assert.equal(fields.paymentMode.defaultValue.length, 2);
    assert.ok(fields.paymentMode.defaultValue.some((item) => item.startsWith("变现·小程序付费｜")));
    assert.ok(fields.paymentMode.defaultValue.some((item) => item.startsWith("变现·广告免费｜")));
    assert.ok(fields.productionForm.defaultValue[0].startsWith("形态·仿真人剧｜"));
    assert.ok(fields.episodeBand.defaultValue[0].startsWith("集数·60–79｜"));
    assert.equal(fields.episodeCount.defaultValue, 70);
    assert.ok(fields.audience.defaultValue[0].startsWith("★ 70 后女性（主受众）｜"));
    assert.equal(fields.hookCount.required, false);
    assert.equal(fields.reversalCount.required, false);
    assert.equal(fields.formula.required, false);
    assert.deepEqual(fields.formula.defaultValue, []);
    assert.equal(fields.differentiation1.required, false);
    assert.equal(fields.differentiation2.required, false);
    assert.ok(result.formSpec.fields.some((field) => field.id === "hookCount"));
    assert.ok(result.formSpec.fields.some((field) => field.id === "reversalCount"));
    assert.ok(result.formSpec.fields.some((field) => field.id === "audience"));
    assert.ok(result.formSpec.fields.some((field) => field.id === "engine"));
    assert.ok(result.formSpec.fields.some((field) => field.id === "themeAxis"));
    assert.ok(result.formSpec.fields.some((field) => field.id === "heroWho"));
    assert.ok(result.formSpec.fields.some((field) => field.id === "differentiation2"));
  } finally {
    db.close();
    rmSync(dir, { recursive: true, force: true, maxRetries: 10, retryDelay: 50 });
  }
});

test("manual form mode opens form from the direct start command", () => {
  const dir = mkdtempSync(join(tmpdir(), "inkScript-router-form-start-"));
  const db = createDatabase(dir);
  try {
    const conversation = {
      preset_id: "form-creation-mode",
      title: "新对话",
      workflow_json: JSON.stringify({
        version: 1,
        presetId: "form-creation-mode",
        stage: "requirements",
        history: [],
        updatedAt: new Date().toISOString()
      })
    };
    const result = routeConversationMessage(db, conversation, "开始创作");
    assert.equal(result.mode, "国内创作模式(手动)");
    assert.equal(result.formSpec.id, "domestic-creation-form");
    assert.match(result.reply, /已为你打开创作参数表单/);
    assert.match(result.reply, /无需先写故事想法/);
  } finally {
    db.close();
    rmSync(dir, { recursive: true, force: true, maxRetries: 10, retryDelay: 50 });
  }
});

test("overseas form mode includes market and localization fields", () => {
  const dir = mkdtempSync(join(tmpdir(), "inkScript-router-form-global-"));
  const db = createDatabase(dir);
  try {
    const conversation = {
      preset_id: "form-overseas-creation-mode",
      title: "新对话",
      workflow_json: JSON.stringify({
        version: 1,
        presetId: "form-overseas-creation-mode",
        stage: "requirements",
        history: [],
        updatedAt: new Date().toISOString()
      })
    };
    const result = routeConversationMessage(db, conversation, "写一个北美市场悬疑短剧");
    assert.equal(result.mode, "海外创作模式(手动)");
    assert.equal(result.formSpec.id, "overseas-creation-form");
    assert.ok(result.formSpec.fields.some((field) => field.id === "marketRegion"));
    assert.ok(result.formSpec.fields.some((field) => field.id === "localization"));
  } finally {
    db.close();
    rmSync(dir, { recursive: true, force: true, maxRetries: 10, retryDelay: 50 });
  }
});

test("submitted creation form does not return another form", () => {
  const dir = mkdtempSync(join(tmpdir(), "inkScript-router-form-submit-"));
  const db = createDatabase(dir);
  try {
    const conversation = {
      preset_id: "form-creation-mode",
      title: "家庭逆袭短剧",
      workflow_json: JSON.stringify({
        version: 1,
        presetId: "form-creation-mode",
        stage: "requirements",
        history: [],
        updatedAt: new Date().toISOString()
      })
    };
    const result = routeConversationMessage(
      db,
      conversation,
      "【创作参数表单】\n剧本题材：复仇逆袭\n钩子数量：8\n反转数量：5"
    );
    assert.equal(result.mode, "国内创作模式(手动)");
    assert.equal(result.formSubmission, true);
    assert.equal(result.formSpec, undefined);
  } finally {
    db.close();
    rmSync(dir, { recursive: true, force: true, maxRetries: 10, retryDelay: 50 });
  }
});

test("general questions do not enter creation mode", () => {
  const dir = mkdtempSync(join(tmpdir(), "inkScript-router-general-"));
  const db = createDatabase(dir);
  try {
    const conversation = { preset_id: "creation-mode" };
    const result = routeConversationMessage(db, conversation, "你好现在是北京时间几点");
    assert.equal(result.mode, "通用对话");
    assert.equal(result.skillIds.length, 0);
    assert.match(result.reply, /北京时间/);
    assert.doesNotMatch(result.reply, /创作模式写作红线已启用/);
  } finally {
    db.close();
    rmSync(dir, { recursive: true, force: true, maxRetries: 10, retryDelay: 50 });
  }
});

test("confirmation continues an active creation workflow", () => {
  const dir = mkdtempSync(join(tmpdir(), "inkScript-router-confirm-"));
  const db = createDatabase(dir);
  try {
    const conversation = {
      preset_id: "creation-mode",
      title: "婆媳冲突短剧",
      workflow_json: JSON.stringify({
        version: 1,
        presetId: "creation-mode",
        stage: "requirements",
        history: [],
        updatedAt: new Date().toISOString()
      })
    };
    const result = routeConversationMessage(db, conversation, "确认");
    assert.equal(result.mode, "国内创作模式(自动)");
    assert.notEqual(result.mode, "通用对话");
  } finally {
    db.close();
    rmSync(dir, { recursive: true, force: true, maxRetries: 10, retryDelay: 50 });
  }
});

test("creation mode blocks L0 handbook redlines", () => {
  const dir = mkdtempSync(join(tmpdir(), "inkScript-router-l0-"));
  const db = createDatabase(dir);
  try {
    const conversation = { preset_id: "creation-mode" };
    const result = routeConversationMessage(db, conversation, "写一个儿童总裁权谋复仇短剧");
    assert.equal(result.mode, "创作模式");
    assert.equal(result.skillIds.length, 0);
    assert.match(result.reply, /L0 红线/);
    assert.match(result.reply, /停止进入创作流程/);
  } finally {
    db.close();
    rmSync(dir, { recursive: true, force: true, maxRetries: 10, retryDelay: 50 });
  }
});

test("benchmark mode prioritizes repair-reskin skill and loads supporting skills", () => {
  const dir = mkdtempSync(join(tmpdir(), "inkScript-router-benchmark-"));
  const db = createDatabase(dir);
  try {
    const conversation = { preset_id: "benchmark-mode" };
    const result = routeConversationMessage(db, conversation, "这是公司自有版权剧本，帮我做完整换皮");
    assert.equal(result.mode, "复刻模式");
    assert.equal(result.skillIds[0], "short-drama-repair-reskin");
    assert.ok(result.skillIds.includes("script-generation-rules"));
    assert.ok(result.skillIds.includes("benchmark-analysis"));
    assert.ok(result.skillIds.includes("benchmark-reskin"));
    assert.equal(result.benchmarkPolicy.allowedMode, "reskin");
    assert.match(result.reply, /A 级必改/);
  } finally {
    db.close();
    rmSync(dir, { recursive: true, force: true, maxRetries: 10, retryDelay: 50 });
  }
});

test("benchmark one-shot command runs repair and reskin without a questionnaire", () => {
  const dir = mkdtempSync(join(tmpdir(), "inkScript-router-benchmark-one-shot-"));
  const db = createDatabase(dir);
  try {
    const conversation = { preset_id: "benchmark-mode" };
    const result = routeConversationMessage(
      db,
      conversation,
      "阶段一＋阶段二",
      [],
      [{ name: "灵矩下载.txt", content: "第1集" }]
    );
    assert.equal(result.skillIds[0], "short-drama-repair-reskin");
    assert.equal(result.benchmarkPolicy.allowedMode, "reskin");
    assert.equal(result.benchmarkPolicy.officialWorkflowRequested, true);
    assert.match(result.reply, /一步跑到底/);
    assert.doesNotMatch(result.reply, /请提供或上传复刻原稿/);
    assert.doesNotMatch(result.reply, /复刻原稿的版权状态/);
  } finally {
    db.close();
    rmSync(dir, { recursive: true, force: true, maxRetries: 10, retryDelay: 50 });
  }
});

test("benchmark one-shot accepts reversed 换皮+修复 wording", () => {
  const dir = mkdtempSync(join(tmpdir(), "inkScript-router-benchmark-reversed-"));
  const db = createDatabase(dir);
  try {
    const conversation = { preset_id: "benchmark-mode" };
    const result = routeConversationMessage(
      db,
      conversation,
      "换皮+修复",
      [],
      [{ name: "灵矩下载.txt", content: "第1集" }]
    );
    assert.equal(result.skillIds[0], "short-drama-repair-reskin");
    assert.equal(result.benchmarkPolicy.allowedMode, "reskin");
    assert.equal(result.benchmarkPolicy.officialWorkflowRequested, true);
    assert.match(result.reply, /一步跑到底/);
  } finally {
    db.close();
    rmSync(dir, { recursive: true, force: true, maxRetries: 10, retryDelay: 50 });
  }
});

test("benchmark mode treats an uploaded script as a one-shot delivery", () => {
  const dir = mkdtempSync(join(tmpdir(), "inkScript-router-benchmark-file-"));
  const db = createDatabase(dir);
  try {
    const conversation = { preset_id: "benchmark-mode" };
    const result = routeConversationMessage(
      db,
      conversation,
      "二婚捡到宝.txt",
      [],
      [{ name: "二婚捡到宝.txt", content: "第1集" }]
    );
    assert.equal(result.skillIds[0], "short-drama-repair-reskin");
    assert.equal(result.benchmarkPolicy.allowedMode, "reskin");
    assert.equal(result.benchmarkPolicy.officialWorkflowRequested, true);
    assert.match(result.reply, /一步跑到底/);
  } finally {
    db.close();
    rmSync(dir, { recursive: true, force: true, maxRetries: 10, retryDelay: 50 });
  }
});

test("iteration mode asks for the prototype script before starting", () => {
  const dir = mkdtempSync(join(tmpdir(), "inkScript-router-iteration-empty-"));
  const db = createDatabase(dir);
  try {
    const conversation = { preset_id: "iteration-mode" };
    const result = routeConversationMessage(db, conversation, "对此剧本进行迭代");
    assert.equal(result.mode, "迭代模式");
    assert.equal(result.skillIds[0], "script-generation-rules");
    assert.match(result.reply, /先手动导入原型剧本/);
    assert.doesNotMatch(result.reply, /爆款体检卡 → N1/);
  } finally {
    db.close();
    rmSync(dir, { recursive: true, force: true, maxRetries: 10, retryDelay: 50 });
  }
});

test("iteration mode starts after the prototype script and iteration command", () => {
  const dir = mkdtempSync(join(tmpdir(), "inkScript-router-iteration-start-"));
  const db = createDatabase(dir);
  try {
    const conversation = { preset_id: "iteration-mode" };
    const result = routeConversationMessage(
      db,
      conversation,
      "对此剧本进行迭代",
      [],
      [{ name: "原型剧本.txt", content: "第1集" }]
    );
    assert.equal(result.mode, "迭代模式");
    assert.equal(result.skillIds[0], "script-generation-rules");
    assert.match(result.reply, /爆款体检卡/);
    assert.match(result.reply, /N1 靶位确认/);
    assert.match(result.reply, /N1 靶位优先级确认前/);
  } finally {
    db.close();
    rmSync(dir, { recursive: true, force: true, maxRetries: 10, retryDelay: 50 });
  }
});
