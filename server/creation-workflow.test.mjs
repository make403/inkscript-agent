import test from "node:test";
import assert from "node:assert/strict";
import {
  advanceWorkflow,
  buildWorkflowPrompt,
  createWorkflowState,
  parseWorkflowState,
  workflowProgress
} from "./creation-workflow.mjs";

test("creation workflow advances only after explicit confirmation", () => {
  const initial = createWorkflowState("creation-mode");
  assert.equal(initial.stage, "requirements");
  assert.equal(advanceWorkflow(initial, "我写一个家庭伦理短剧").stage, "requirements");
  const selection = advanceWorkflow(initial, "确认");
  assert.equal(selection.stage, "selection");
  const setup = advanceWorkflow(selection, "继续");
  assert.equal(setup.stage, "setup");
  assert.equal(workflowProgress(setup).currentIndex, 2);
});

test("workflow state is serialized and included in the model prompt", () => {
  const state = parseWorkflowState(JSON.stringify(createWorkflowState("overseas-creation-mode")));
  const prompt = buildWorkflowPrompt(state);
  assert.match(prompt, /当前创作阶段：自动识别/);
  assert.match(prompt, /选型与防雷同/);
  assert.match(prompt, /不得越过当前阶段/);
});

test("form creation mode starts with a parameter form stage", () => {
  const state = createWorkflowState("form-creation-mode");
  assert.equal(state.stage, "requirements");
  const prompt = buildWorkflowPrompt(state);
  assert.match(prompt, /当前创作阶段：表单参数/);
  assert.match(prompt, /收到提交后再进入选型/);
});

test("benchmark mode uses the reskin workflow", () => {
  const state = createWorkflowState("benchmark-mode");
  assert.equal(state.stage, "source");
  const analysis = advanceWorkflow(state, "确认");
  assert.equal(analysis.stage, "analysis");
  const prompt = buildWorkflowPrompt(analysis);
  assert.match(prompt, /机制拆解/);
  assert.match(prompt, /换皮方案/);
  assert.match(prompt, /骨架校验/);
});

test("iteration mode uses the仿生迭代 workflow", () => {
  const state = createWorkflowState("iteration-mode");
  assert.equal(state.stage, "source");
  const checkup = advanceWorkflow(state, "确认");
  assert.equal(checkup.stage, "checkup");
  const prompt = buildWorkflowPrompt(checkup);
  assert.match(prompt, /爆款体检卡/);
  assert.match(prompt, /迭代方案/);
  assert.match(prompt, /守恒对账/);
  assert.match(prompt, /过审复核/);
});
