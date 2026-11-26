import test from "node:test";
import assert from "node:assert/strict";
import {
  benchmarkChangeLevels,
  benchmarkSelfChecks,
  buildBenchmarkPrompt,
  evaluateBenchmarkPolicy
} from "./benchmark-reskin.mjs";

test("benchmark reskin policy requires authorization for complete reskin", () => {
  const blocked = evaluateBenchmarkPolicy("帮我按这个剧本换皮");
  assert.equal(blocked.allowedMode, "analysis_only");
  assert.match(blocked.warnings.join("\n"), /未确认授权/);
  const allowed = evaluateBenchmarkPolicy("这是公司自有版权剧本，帮我换皮");
  assert.equal(allowed.allowedMode, "reskin");
  assert.equal(allowed.authorized, true);
});

test("benchmark prompt includes A/B/C boundaries and strict self-check", () => {
  const prompt = buildBenchmarkPrompt({ allowedMode: "analysis", authorized: false });
  assert.equal(Object.keys(benchmarkChangeLevels).length, 3);
  assert.equal(benchmarkSelfChecks.length, 21);
  assert.match(prompt, /A 级必改/);
  assert.match(prompt, /B 级可调/);
  assert.match(prompt, /C 级禁改/);
  assert.match(prompt, /口语层改写率/);
  assert.match(prompt, /正文无标红/);
});

test("benchmark policy detects full dialogue rewrite requirements", () => {
  const policy = evaluateBenchmarkPolicy("已授权，全部对话中译中，每句都改，不能照搬原文");
  assert.equal(policy.dialogueRewriteRequested, true);
  assert.match(buildBenchmarkPrompt(policy), /逐句对白必须与原文不同/);
});

test("official repair-reskin commands run as one authorized workflow", () => {
  const policy = evaluateBenchmarkPolicy("阶段一＋阶段二");
  assert.equal(policy.officialWorkflowRequested, true);
  assert.equal(policy.dialogueRewriteRequested, true);
  assert.equal(policy.allowedMode, "reskin");
  assert.match(buildBenchmarkPrompt(policy), /short-drama-repair-reskin/);
  assert.match(buildBenchmarkPrompt(policy), /禁止摘要化和压缩/);
});

test("reversed 换皮+修复 wording is treated as the official workflow", () => {
  const policy = evaluateBenchmarkPolicy("换皮+修复");
  assert.equal(policy.officialWorkflowRequested, true);
  assert.equal(policy.dialogueRewriteRequested, true);
  assert.equal(policy.allowedMode, "reskin");
});
